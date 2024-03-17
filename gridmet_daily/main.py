import argparse
from datetime import datetime, timedelta, timezone
# import logging
import os
import pprint
import re
import time

import ee
from flask import abort, Response

# import openet.core.utils as utils
from swb import daily_ke
# from openet.core.swb import daily_ke
# from openet.sims.interpolate import daily_ke

# TODO: Write the export tool name and version to the assets
# TOOL_NAME = 'swb_asset_export'
# # TOOL_NAME = os.path.basename(__file__)
TOOL_VERSION = '0.1.0'

PROJECT_NAME = 'openet'
ASSET_COLL_ID = f'projects/openet/assets/soil/ke/conus/gridmet/daily/v1'
ETO_SOURCE_COLL_ID = 'projects/openet/assets/reference_et/conus/gridmet/daily/v1'
# ASSET_COLL_ID = f'projects/openet/soil/ke/conus/gridmet/daily/v1'
# ETO_SOURCE_COLL_ID = 'projects/openet/reference_et/conus/gridmet/daily/v1'
# ASSET_COLL_ID = f'projects/openet/soil/ke/gridmet/daily/v0'
# ETO_SOURCE_COLL_ID = 'projects/openet/reference_et/gridmet/daily'
ETO_SOURCE_BAND_NAME = 'eto'
PPT_SOURCE_COLL_ID = 'IDAHO_EPSCOR/GRIDMET'
PPT_SOURCE_BAND_NAME = 'pr'
START_DAY_OFFSET = 90
END_DAY_OFFSET = 3
TODAY_DT = datetime.today()
# TODAY_DT = datetime.now(timezone=timezone.utc)

if 'FUNCTION_REGION' in os.environ:
    # Logging is not working correctly in cloud functions for Python 3.8+
    # Following workflow suggested in this issue:
    # https://issuetracker.google.com/issues/124403972
    import google.cloud.logging
    log_client = google.cloud.logging.Client(project=PROJECT_NAME)
    log_client.setup_logging(log_level=20)
    import logging
    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger(__name__)
    logger.setLevel(logging.INFO)
else:
    import logging
    # logging.basicConfig(level=logging.INFO, format='%(message)s')
    logging.getLogger('earthengine-api').setLevel(logging.INFO)
    logging.getLogger('googleapiclient').setLevel(logging.INFO)
    logging.getLogger('requests').setLevel(logging.INFO)
    logging.getLogger('urllib3').setLevel(logging.INFO)

if 'FUNCTION_REGION' in os.environ:
    # Assume code is deployed to a cloud function
    logging.debug(f'\nInitializing GEE using application default credentials')
    import google.auth
    credentials, project_id = google.auth.default(
        default_scopes=['https://www.googleapis.com/auth/earthengine']
    )
    ee.Initialize(credentials)
else:
    ee.Initialize()


def gridmet_daily_soil_ke_asset_export(
        tgt_dt,
        spinup_days=24,
        overwrite_flag=False,
        reverse_flag=False
        ):
    """

    Parameters
    ----------
    tgt_dt : datetime
    spinup_days : int, optional
    overwrite_flag : bool, optional
        If True, overwrite existing assets (the default is False).
    reverse_flag : bool, optional
        If True, process dates in reverse order (the default is False).

    Returns
    -------

    """
    logging.info(f'GRIDMET Daily Soil Water Balance Ke - {tgt_dt.strftime("%Y-%m-%d")}')
    # response = f'GRIDMET Daily Soil Water Balance Ke - {tgt_dt.strftime("%Y-%m-%d")}'

    asset_dt_fmt = '%Y%m%d'
    # export_id = '{}_{}'.format(
    #     ASSET_COLL_ID.replace('projects/openet/', '').replace('/', '_'),
    #     tgt_dt.strftime(asset_dt_fmt)
    # )
    export_id = f'gridmet_daily_ke_{tgt_dt.strftime(asset_dt_fmt)}'
    asset_id = f'{ASSET_COLL_ID}/{tgt_dt.strftime(asset_dt_fmt)}'

    meteo_resample = 'bicubic'
    ke_max = 1.2

    # # Using the EEFlux soil assets
    # fc_id = 'projects/eeflux/soils/gsmsoil_mu_a_fc_10cm_albers_100'
    # wp_id = 'projects/eeflux/soils/gsmsoil_mu_a_wp_10cm_albers_100'
    # field_capacity = ee.Image(fc_id).rename('fc')
    # wilting_point = ee.Image(wp_id).rename('wp')
    # # Mask out the nodata ocean pixels
    # field_capacity = field_capacity.updateMask(field_capacity.gt(-1))
    # wilting_point = wilting_point.updateMask(wilting_point.gt(-1))
    # # # Setting the mask value to 0 instead of -1
    # # #   will mask out all the inland water pixels and some land pixels
    # # field_capacity = field_capacity.updateMask(field_capacity.gt(0))
    # # wilting_point = wilting_point.updateMask(wilting_point.gt(0))

    # The OpenET version have the oceans masked
    fc_id = 'projects/openet/assets/soil/ancillary/gsmsoil_mu_a_fc_10cm_albers_100'
    wp_id = 'projects/openet/assets/soil/ancillary/gsmsoil_mu_a_wp_10cm_albers_100'
    field_capacity = ee.Image(fc_id).rename('fc')
    wilting_point = ee.Image(wp_id).rename('wp')

    geo_300m = [300, 0, -2356063.593079361, 0, -300, 1565755.9951210637]
    shape_300m = [15381, 9562]
    geo_100m = [100, 0, -2356063.593079361, 0, -100, 1565755.9951210637]
    shape_100m = [46143, 28955]
    crs = (
        'PROJCS["USA_Contiguous_Albers_Equal_Area_Conic",'
        'GEOGCS["NAD83",DATUM["North_American_Datum_1983",'
        'SPHEROID["GRS 1980", 6378137.0, 298.2572221010002,'
        'AUTHORITY["EPSG","7019"]],AUTHORITY["EPSG","6269"]],'
        'PRIMEM["Greenwich", 0.0],UNIT["degree", 0.017453292519943295],'
        'AXIS["Longitude", EAST],AXIS["Latitude", NORTH],'
        'AUTHORITY["EPSG","4269"]],PROJECTION["Albers_Conic_Equal_Area"],'
        'PARAMETER["central_meridian", -96.0],'
        'PARAMETER["latitude_of_origin", 37.5],'
        'PARAMETER["standard_parallel_1", 29.5],'
        'PARAMETER["false_easting", 0.0],PARAMETER["false_northing", 0.0],'
        'PARAMETER["standard_parallel_2", 45.5],'
        'UNIT["m", 1.0],AXIS["x", EAST],AXIS["y", NORTH]]'
    )

    if ee.data.getInfo(asset_id):
        if overwrite_flag:
            try:
                ee.data.deleteAsset(asset_id)
            except Exception as e:
                return f'{export_id} - An error occurred while trying to '\
                       f'delete the existing asset, skipping\n{e}\n'
        else:
            return f'{export_id} - The asset already exists and overwrite '\
                   f'is False, skipping\n'

    ke_start_dt = tgt_dt - timedelta(days=spinup_days)
    ke_end_dt = tgt_dt + timedelta(days=1)
    # Note, the precipitation collection needs one extra day on the end
    ppt_end_dt = tgt_dt + timedelta(days=2)
    logging.debug(f'  Start: {ke_start_dt.strftime("%Y-%m-%d")}')
    logging.debug(f'  End:   {ke_end_dt.strftime("%Y-%m-%d")} (exclusive)')

    eto_coll = (
        ee.ImageCollection(ETO_SOURCE_COLL_ID)
        .filterDate(ke_start_dt.strftime('%Y-%m-%d'), ke_end_dt.strftime('%Y-%m-%d'))
        .select([ETO_SOURCE_BAND_NAME], ['et_reference'])
    )

    ppt_coll = (
        ee.ImageCollection(PPT_SOURCE_COLL_ID)
        .filterDate(ke_start_dt.strftime('%Y-%m-%d'), ppt_end_dt.strftime('%Y-%m-%d'))
        .select([PPT_SOURCE_BAND_NAME], ['precipitation'])
    )

    # Build the daily Ke image collection
    ke_coll = daily_ke(
        et_reference=eto_coll,
        precipitation=ppt_coll,
        field_capacity=field_capacity,
        wilting_point=wilting_point,
        resample_method=meteo_resample,
        et_reference_band='et_reference',
        precipitation_band='precipitation',
        ke_max=ke_max,
    )

    # Get the last Ke image from the collection
    ke_img = ke_coll.limit(1, 'system:time_start', False).first().select(['ke'])

    # Goal is to run the SWB calculation at the native (100m) resolution
    #   and then aggregate the final Ke image up to 300m
    # If we don't do anything the export call seems to run at 300m (nearest)
    #   which causes artifacts in the output image
    ke_img = (
        ke_img.setDefaultProjection(crs, geo_100m)
        .reduceResolution(ee.Reducer.mean(), False, 65000)
        .reproject(crs, geo_300m)
        .updateMask(1)
    )

    # CGM - Tried doing something similar with just setting resample
    #   but output didn't look right
    # ke_img = ke_img.setDefaultProjection(crs, geo_100m)
    #     .resample('bicubic').reproject(crs, geo_300m)

    # # Might want to add a little bit more smoothing to the output image
    # # Check if this needs an extra reproject call (probably not)
    # ke_img = ke_img.focalMean({radius: 1.5, units: 'pixels'})

    # Build the properties dictionary
    properties = {
        'date_ingested': TODAY_DT.strftime('%Y-%m-%d'),
        'et_reference_source': ETO_SOURCE_COLL_ID,
        'et_reference_band': ETO_SOURCE_BAND_NAME,
        'et_reference_resample': meteo_resample,
        'field_capacity_source': fc_id,
        'wilting_point_source': wp_id,
        'precipitation_source': PPT_SOURCE_COLL_ID,
        'precipitation_resample': meteo_resample,
        'spinup_days': spinup_days,
        # 'swb_verison':
        'tool_version': TOOL_VERSION,
    }

    # Set the GRIDMET status property
    if 'gridmet' in ETO_SOURCE_COLL_ID.lower():
        try:
            gridmet_status = eto_coll.aggregate_histogram('status').getInfo()
        except Exception as e:
            logging.warning('  Could not get gridmet status, skipping')
            return f'{export_name} - Could not get gridmet status, skipping\n'

        # CGM - Is setting the status to permanent the right else condition?
        if 'provisional' in gridmet_status.keys():
            properties['gridmet_status'] = 'provisional'
        else:
            properties['gridmet_status'] = 'permanent'

    # Convert to float to save space
    ke_img = ke_img.set(properties).float()

    try:
        task = ee.batch.Export.image.toAsset(
            ke_img,
            description=export_id,
            assetId=asset_id,
            dimensions=shape_300m,
            crs=crs,
            crsTransform=f'[{",".join(map(str, geo_300m))}]',
            maxPixels=int(1E10),
            # pyramidingPolicy='mean',
        )
    except Exception as e:
        logging.exception(e)
        return f'{export_id} - Unhandled Exception: {e}'

    logging.info(f'  Starting export task')
    try:
        task.start()
    except Exception as e:
        logging.exception(e)
        return f'{export_id} - Unhandled Exception: {e}'

    return f'{export_id} - {task.id}\n'

    #### DEADBEEF - Code to test various output projections
    # if crs == 'albers':
    #     # Default soils data projection
    #     # image_info = ee.Image('projects/eeflux/soils/gsmsoil_mu_a_fc_10cm_albers_100')\
    #     #     .projection().getInfo()
    #     if cellsize == 100:
    #         transform = [100, 0, -2356063.593079361, 0, -100, 1565755.9951210637]
    #         dimensions = [46143, 28955]
    #     elif cellsize == 300:
    #         transform = [300, 0, -2356063.593079361, 0, -300, 1565755.9951210637]
    #         dimensions = [15381, 9562]
    #     else:
    #         raise ValueError('unsupported cellsize')
    #
    #     soil_transform = [100, 0, -2356063.593079361, 0, -100, 1565755.9951210637]
    #     crs = (
    #         'PROJCS["USA_Contiguous_Albers_Equal_Area_Conic",'
    #         'GEOGCS["NAD83",DATUM["North_American_Datum_1983",'
    #         'SPHEROID["GRS 1980", 6378137.0, 298.2572221010002,'
    #         'AUTHORITY["EPSG","7019"]],AUTHORITY["EPSG","6269"]],'
    #         'PRIMEM["Greenwich", 0.0],UNIT["degree", 0.017453292519943295],'
    #         'AXIS["Longitude", EAST],AXIS["Latitude", NORTH],'
    #         'AUTHORITY["EPSG","4269"]],PROJECTION["Albers_Conic_Equal_Area"],'
    #         'PARAMETER["central_meridian", -96.0],'
    #         'PARAMETER["latitude_of_origin", 37.5],'
    #         'PARAMETER["standard_parallel_1", 29.5],'
    #         'PARAMETER["false_easting", 0.0],PARAMETER["false_northing", 0.0],'
    #         'PARAMETER["standard_parallel_2", 45.5],'
    #         'UNIT["m", 1.0],AXIS["x", EAST],AXIS["y", NORTH]]'
    #     )
    # # elif crs == 'albers84'
    # #     # NLCD Projection but at 300m
    # #     transform = [300, 0, -2493045, 0, -300, 3310005]
    # #     dimensions = [16119, 10443]
    # #     # transform = [100, 0, -2493045, 0, -100, 3310005]
    # #     # dimensions = [, ]
    # #     # transform = [30, 0, -2493045, 0, -30, 3310005]
    # #     # dimensions = [161190, 104424]
    # #     crs = (
    # #         'PROJCS["Albers Conical Equal Area",GEOGCS["WGS 84",DATUM["WGS_1984",'
    # #         'SPHEROID["WGS 84", 6378137.0, 298.257223563, AUTHORITY["EPSG","7030"]],'
    # #         'AUTHORITY["EPSG","6326"]],PRIMEM["Greenwich", 0.0],'
    # #         'UNIT["degree", 0.017453292519943295],'
    # #         'AXIS["Longitude", EAST],AXIS["Latitude", NORTH],'
    # #         'AUTHORITY["EPSG","4326"]],PROJECTION["Albers_Conic_Equal_Area"],'
    # #         'PARAMETER["central_meridian", -96.0],'
    # #         'PARAMETER["latitude_of_origin", 23.0],'
    # #         'PARAMETER["standard_parallel_1", 29.5],'
    # #         'PARAMETER["false_easting", 0.0],'
    # #         'PARAMETER["false_northing", 0.0],'
    # #         'PARAMETER["standard_parallel_2", 45.5],'
    # #         'UNIT["m", 1.0],AXIS["x", EAST],AXIS["y", NORTH]]'
    # #     )
    # elif crs == '4326':
    #     crs = 'EPSG:4326'
    #     extent = [-125.0, 25.0, -65.0, 49.5]
    #     # 0.005  (1/200) would be 555m at the equator, ~340m at 40deg
    #     # 0.004  (1/250) would be 444m at the equator, ~255m at 40deg
    #     # 0.0025 (1/400) would be 278m at the equator, ~212m at 40deg
    #     # 0.002  (1/500) would be 222m at the equator, ~170m at 40deg
    #     # 0.001 (1/1000) would be 111m at the equator,  ~85m at 40deg
    #
    #     transform = [cellsize, 0, extent[0], 0, -cellsize, extent[3]]
    #     dimensions = [
    #         int(math.ceil(abs(extent[2] - extent[0]) / transform[0])),
    #         int(math.ceil(abs(extent[3] - extent[1]) / transform[0]))
    #     ]
    #     # print(dimensions)
    #     # input('ENTER')
    #
    # ####


def cron_scheduler(request):
    """Responds to any HTTP request.

    Parameters
    ----------
    request (flask.Request): HTTP request object.

    Returns
    -------
    The response text or any set of values that can be turned into a
    Response object using
    `make_response <http://flask.pocoo.org/docs/1.0/api/#flask.Flask.make_response>`.

    """
    response = 'Generate Daily Bias Corrected GRIDMET Reference ET Images\n'

    request_json = request.get_json(silent=True)
    request_args = request.args

    # Default start and end date to None if not set
    if request_json and 'start' in request_json:
        start_date = request_json['start']
    elif request_args and 'start' in request_args:
        start_date = request_args['start']
    else:
        start_date = None

    if request_json and 'end' in request_json:
        end_date = request_json['end']
    elif request_args and 'end' in request_args:
        end_date = request_args['end']
    else:
        end_date = None

    if not start_date and not end_date:
        # Process the last 90 days by default
        # response += f'Processing last {default_days} days\n'
        start_dt = TODAY_DT - timedelta(days=START_DAY_OFFSET)
        end_dt = TODAY_DT - timedelta(days=END_DAY_OFFSET)
    elif start_date and end_date:
        # Only process custom range if start and end are both set
        # Limit the end date to the current date
        try:
            start_dt = datetime.strptime(start_date, '%Y-%m-%d')
            end_dt = min(
                datetime.strptime(end_date, '%Y-%m-%d'),
                TODAY_DT - timedelta(days=1)
            )
        except ValueError as e:
            response = 'Error parsing start and/or end date\n'
            response += str(e)
            abort(404, description=response)

        if start_dt > end_dt:
            abort(404, description='Start date must be before end date')
        elif (end_dt - start_dt) > timedelta(days=400):
            abort(404, description='No more than 1 year can be processed in a single request')
        # if start_dt < datetime(1980, 1, 1):
        #     logging.debug('Start Date: {} - no GRIDMET images before '
        #                   '1980-01-01'.format(start_dt.strftime('%Y-%m-%d')))
        #     start_dt = datetime(1980, 1, 1)
    else:
        abort(404, description='Both start and end date must be specified')

    response += f'Start Date: {start_dt.strftime("%Y-%m-%d")}\n'
    response += f'End Date:   {end_dt.strftime("%Y-%m-%d")}\n'

    args = {
        'start_dt': start_dt,
        'end_dt': end_dt,
    }

    for tgt_dt in gridmet_dates(**args):
        logging.info(f'Date: {tgt_dt.strftime("%Y-%m-%d")}')
        # response += 'Date: {}\n'.format(tgt_dt.strftime('%Y-%m-%d'))
        response += gridmet_daily_soil_ke_asset_export(tgt_dt, overwrite_flag=True)

    return Response(response, mimetype='text/plain')


def gridmet_dates(start_dt, end_dt, overwrite_flag=False):
    """"""
    logging.debug('\nBuilding GRIDMET date list')
    logging.debug(f'  {start_dt.strftime("%Y-%m-%d")}')
    logging.debug(f'  {end_dt.strftime("%Y-%m-%d")}')

    task_id_re = re.compile('gridmet_daily_ke_(?P<date>\d{8})')

    # Figure out which asset dates need to be ingested
    # Start with a list of dates to check
    # logging.debug('\nBuilding Date List')
    test_dt_list = list(date_range(start_dt, end_dt, skip_leap_days=False))
    if not test_dt_list:
        logging.info('Empty date range')
        return []
    # logging.info('\nTest dates: {}'.format(
    #     ', '.join(map(lambda x: x.strftime('%Y-%m-%d'), test_dt_list))))

    # Check if any of the needed dates are currently being ingested
    # Check task list before checking asset list in case a task switches
    #   from running to done before the asset list is retrieved.
    task_id_list = [
        desc.replace('\nAsset ingestion: ', '')
        for desc in get_ee_tasks(states=['RUNNING', 'READY']).keys()
    ]
    task_dates = {
        datetime.strptime(m.group('date'), '%Y%m%d').strftime('%Y-%m-%d')
        for task_id in task_id_list for m in [task_id_re.search(task_id)] if m
    }
    # logging.debug(f'\nTask dates: {", ".join(sorted(task_dates))}')

    # Switch date list to be dates that are missing
    test_dt_list = [
        dt for dt in test_dt_list
        if overwrite_flag or dt.strftime('%Y-%m-%d') not in task_dates
    ]
    if not test_dt_list:
        logging.info('All dates are queued for export')
        return []
    # else:
    #     logging.info('\nMissing asset dates: {}'.format(', '.join(
    #         map(lambda x: x.strftime('%Y-%m-%d'), test_dt_list))))


    # Bump end date for filterDate() calls
    filter_end_dt = end_dt + timedelta(days=1)


    # Build date lists for each status type
    # Note these are YYYYMMDD date strings (without hyphens)
    # CGM - Switched to building each date list with a separate
    #   aggregate_array().getInf() call to process longer time periods
    try:
        src_date_coll = (
            ee.ImageCollection(ETO_SOURCE_COLL_ID)
            .filterDate(start_dt.strftime('%Y-%m-%d'), filter_end_dt.strftime('%Y-%m-%d'))
        )
        src_perm_dates = get_info(
            src_date_coll.filterMetadata('status', 'equals', 'permanent')
            .aggregate_array('system:index')
        )
        src_prov_dates = get_info(
            src_date_coll.filterMetadata('status', 'equals', 'provisional')
            .aggregate_array('system:index')
        )
        src_early_dates = get_info(
            src_date_coll.filterMetadata('status', 'equals', 'early')
            .aggregate_array('system:index')
        )
        src_dates = src_perm_dates + src_prov_dates + src_early_dates
    except Exception as e:
        abort(404, description='Error making source date getInfo calls')
    # logging.debug('\nSource Permanent')
    # logging.debug(src_perm_dates)
    # logging.debug('Source Provisional')
    # logging.debug(src_prov_dates)
    # logging.debug('Source Early')
    # logging.debug(src_early_dates)

    try:
        tgt_date_coll = (
            ee.ImageCollection(ASSET_COLL_ID)
            .filterDate(start_dt.strftime('%Y-%m-%d'), filter_end_dt.strftime('%Y-%m-%d'))
        )
        tgt_perm_dates = get_info(
            tgt_date_coll.filterMetadata('status', 'equals', 'permanent')
            .aggregate_array('system:index')
        )
        tgt_prov_dates = get_info(
            tgt_date_coll.filterMetadata('status', 'equals', 'provisional')
            .aggregate_array('system:index')
        )
        tgt_early_dates = get_info(
            tgt_date_coll.filterMetadata('status', 'equals', 'early')
            .aggregate_array('system:index')
        )
        tgt_dates = tgt_perm_dates + tgt_prov_dates + tgt_early_dates
    except Exception as e:
        abort(404, description='Error making target date getInfo calls')
    # logging.debug('\nTarget Permanent')
    # logging.debug(tgt_perm_dates)
    # logging.debug('Target Provisional')
    # logging.debug(tgt_prov_dates)
    # logging.debug('Target Early')
    # logging.debug(tgt_early_dates)

    tgt_dt_list = []
    for test_dt in test_dt_list:
        test_date = test_dt.strftime('%Y%m%d')
        logging.debug(f'{test_date}')
        if test_date not in src_dates:
            logging.debug('  No source image available, skipping')
            # response += '  No source image available, skipping\n'
            continue
        elif overwrite_flag and (test_date in tgt_perm_dates):
            logging.debug('  Overwriting existing permanent target image')
            # CGM Delete call will be made inside main function
            # ee.data.deleteAsset(target_img_id)
        elif overwrite_flag and (test_date in tgt_prov_dates):
            logging.debug('  Overwriting existing provisional target image')
            # ee.data.deleteAsset(target_img_id)
        elif test_date in tgt_perm_dates:
            logging.debug('  Permanent target already exists, skipping')
            # response += '  Permanent target already exists, skipping\n'
            continue
        elif test_date in src_dates and test_date not in tgt_dates:
            logging.debug('  New image')
            # response += '  New image\n'
        elif (test_date in src_perm_dates and
                  (test_date in tgt_prov_dates or test_date in tgt_early_dates)):
            logging.debug('  New permanent image, overwriting')
            # response += '  New permanent image, overwriting\n'
            # CGM Delete call will be made inside main function
            # ee.data.deleteAsset(target_img_id)
        elif test_date in src_prov_dates and test_date in tgt_early_dates:
            logging.debug('  New provisional image, overwriting')
            # response += '  New provisional image, overwriting\n'
            # ee.data.deleteAsset(target_img_id)
        elif test_date in src_early_dates:
            logging.debug('  Early image, overwriting')
            # response += '  Early image, overwriting\n'
            # ee.data.deleteAsset(target_img_id)
        else:
            logging.debug('  No updated image, skipping')
            # response += '  No updated image, skipping\n'
            continue

        tgt_dt_list.append(test_dt)

    return tgt_dt_list


def date_range(start_dt, end_dt, days=1, skip_leap_days=False):
    """Generate dates within a range (inclusive)

    Parameters
    ----------
    start_dt : datetime
        Start date.
    end_dt : datetime
        End date.
    days : int, optional
        Step size (the default is 1).
    skip_leap_days : bool, optional
        If True, skip leap days while incrementing (the default is True).

    Yields
    ------
    datetime

    """
    import copy
    curr_dt = copy.copy(start_dt)
    while curr_dt <= end_dt:
        if not skip_leap_days or curr_dt.month != 2 or curr_dt.day != 29:
            yield curr_dt
        curr_dt += timedelta(days=days)
        

def get_ee_tasks(states=['RUNNING', 'READY'], verbose=False, retries=6):
    """Return current active tasks

    Parameters
    ----------
    states : list, optional
        List of task states to check (the default is ['RUNNING', 'READY']).
    verbose : bool, optional
        This parameter is deprecated and is no longer being used.
        To get verbose logging of the active tasks use utils.print_ee_tasks().
    retries : int, optional
        The number of times to retry getting the task list if there is an error.

    Returns
    -------
    dict : task descriptions (key) and full task info dictionary (value)

    """
    logging.debug('\nRequesting Task List')
    task_list = None
    for i in range(1, retries):
        try:
            # TODO: getTaskList() is deprecated, switch to listOperations()
            task_list = ee.data.getTaskList()
            # task_list = ee.data.listOperations()
            break
        except Exception as e:
            logging.warning(f'  Error getting task list, retrying ({i}/{retries})\n  {e}')
            time.sleep(i ** 3)
    if task_list is None:
        raise Exception('\nUnable to retrieve task list, exiting')

    task_list = sorted(
        [task for task in task_list if task['state'] in states],
        key=lambda t: (t['state'], t['description'], t['id'])
    )
    # task_list = sorted([
    #     [t['state'], t['description'], t['id']] for t in task_list
    #     if t['state'] in states
    # ])

    # Convert the task list to a dictionary with the task name as the key
    return {task['description']: task for task in task_list}


def get_info(ee_obj, max_retries=4):
    """Make an exponential back off getInfo call on an Earth Engine object"""
    # output = ee_obj.getInfo()
    output = None
    for i in range(1, max_retries):
        try:
            output = ee_obj.getInfo()
        except ee.ee_exception.EEException as e:
            if ('Earth Engine memory capacity exceeded' in str(e) or
                    'Earth Engine capacity exceeded' in str(e) or
                    'Too many concurrent aggregations' in str(e) or
                    'Computation timed out.' in str(e)):
                # TODO: Maybe add 'Connection reset by peer'
                logging.info(f'    Resending query ({i}/{max_retries})')
                logging.info(f'    {e}')
            else:
                # TODO: What should happen for unhandled EE exceptions?
                logging.info('    Unhandled Earth Engine exception')
                logging.info(f'    {e}')
        except Exception as e:
            logging.info(f'    Resending query ({i}/{max_retries})')
            logging.debug(f'    {e}')

        if output:
            break
        else:
            time.sleep(i ** 3)

    return output


# CGM - This is a modified copy of openet.utils.delay_task()
#   It was changed to take and return the number of ready tasks
#   This change may eventually be pushed to openet.utils.delay_task()
def delay_task(ready_task_count, delay_time=0, max_ready=3000):
    """Delay script execution based on number of READY tasks

    Parameters
    ----------
    ready_task_count : int
    delay_time : float, int
        Delay time in seconds between starting export tasks or checking the
        number of queued tasks if "max_ready" is > 0.  The default is 0.
        The delay time will be set to a minimum of 10 seconds if max_ready > 0.
    max_ready : int, optional
        Maximum number of queued "READY" tasks.

    Returns
    -------
    ready_task_count

    """
    # Force delay time to be a positive value
    # (since parameter used to support negative values)
    if delay_time < 0:
        delay_time = abs(delay_time)

    if (max_ready <= 0 or max_ready >= 3000) and delay_time > 0:
        # Assume max_ready was not set and just wait the delay time
        logging.debug(f'  Pausing {delay_time} seconds')
        time.sleep(delay_time)
        ready_task_count = 0
    elif ready_task_count < max_ready:
        # Skip waiting if the number of ready tasks is below the max
        logging.debug(f'  Ready tasks: {ready_task_count}')
    else:
        # Don't continue to the next export until the number of READY tasks
        # is greater than or equal to "max_ready"

        # Force delay_time to be at least 10 seconds if max_ready is set
        #   to avoid excessive EE calls
        delay_time = max(delay_time, 10)

        # Make an initial pause before checking tasks lists to allow
        #   for previous export to start up.
        logging.debug(f'  Pausing {delay_time} seconds')
        time.sleep(delay_time)

        while True:
            ready_task_count = len(get_ee_tasks().keys())
            logging.debug(f'  Ready tasks: {ready_task_count}')
            if ready_task_count >= max_ready:
                logging.debug(f'  Pausing {delay_time} seconds')
                time.sleep(delay_time)
            else:
                logging.debug('  Continuing iteration')
                break

    return ready_task_count


def arg_valid_date(input_date):
    """Check that a date string is ISO format (YYYY-MM-DD)

    This function is used to check the format of dates entered as command
      line arguments.
    DEADBEEF - It would probably make more sense to have this function
      parse the date using dateutil parser (http://labix.org/python-dateutil)
      and return the ISO format string

    Parameters
    ----------
    input_date : string

    Returns
    -------
    datetime

    Raises
    ------
    ArgParse ArgumentTypeError

    """
    try:
        return datetime.strptime(input_date, "%Y-%m-%d")
    except ValueError:
        raise argparse.ArgumentTypeError(f'Not a valid date: "{input_date}"')


def arg_valid_file(file_path):
    """Argparse specific function for testing if file exists

    Convert relative paths to absolute paths
    """
    if os.path.isfile(os.path.abspath(os.path.realpath(file_path))):
        return os.path.abspath(os.path.realpath(file_path))
        # return file_path
    else:
        raise argparse.ArgumentTypeError(f'{file_path} does not exist')


def arg_parse():
    """"""
    parser = argparse.ArgumentParser(
        description='Export CONUS daily Ke assets',
        formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    parser.add_argument(
        '--start', type=arg_valid_date, metavar='YYYY-MM-DD', default=None,
        help='Start date')
    parser.add_argument(
        '--end', type=arg_valid_date, metavar='YYYY-MM-DD', default=None,
        help='End date (inclusive)')
    parser.add_argument(
        '--spinup', default=24, type=int,
        help='Number of extra days to include at the beginning for model spinup')
    parser.add_argument(
        '--delay', default=600, type=float,
        help='Delay (in seconds) between each export tasks')
    parser.add_argument(
        '--ready', default=100, type=int,
        help='Maximum number of queued READY tasks')
    parser.add_argument(
        '--key', type=arg_valid_file, metavar='FILE',
        help='Earth Engine service account JSON key file')
    parser.add_argument(
        '--overwrite', default=False, action='store_true',
        help='Force overwrite of existing files')
    parser.add_argument(
        '--reverse', default=False, action='store_true',
        help='Process WRS2 tiles in reverse order')
    parser.add_argument(
        '--debug', default=logging.INFO, const=logging.DEBUG,
        help='Debug level logging', action='store_const', dest='loglevel')

    args = parser.parse_args()

    return args


if __name__ == '__main__':
    args = arg_parse()
    logging.basicConfig(level=args.loglevel, format='%(message)s')

    # if args.key and 'FUNCTION_REGION' not in os.environ:
    if args.key:
        logging.info(f'\nInitializing GEE using user key file: {args.key}')
        try:
            ee.Initialize(ee.ServiceAccountCredentials('_', key_file=args.key))
        except ee.ee_exception.EEException:
            raise Exception('Unable to initialize GEE using user key file')
    else:
        logging.info('\nInitializing Earth Engine using user credentials')
        ee.Initialize()

    ready_tasks = len(get_ee_tasks().keys())

    ingest_dt_list = gridmet_dates(args.start, args.end, overwrite_flag=args.overwrite)

    for ingest_dt in sorted(ingest_dt_list, reverse=args.reverse):
        # logging.info(f'Date: {ingest_dt.strftime("%Y-%m-%d")}')
        response = gridmet_daily_soil_ke_asset_export(
            ingest_dt, overwrite_flag=args.overwrite
        )
        logging.info(f'  {response}')

        ready_tasks += 1
        ready_tasks = delay_task(ready_tasks, args.delay, args.ready)

    # from unittest.mock import Mock
    # data = {
    #     'overwrite': args.overwrite_flag,
    # }
    # if args.start and args.end:
    #     data['start'] = args.start.strftime("%Y-%m-%d")
    #     data['end'] = args.end.strftime("%Y-%m-%d")
    # req = Mock(get_json=Mock(return_value=data), args=data)
    # response = cron_scheduler(req)
    # print(response)
