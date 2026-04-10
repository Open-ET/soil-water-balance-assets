import argparse
from datetime import datetime, timedelta, timezone
import os
import pprint
import re
import time

import ee
from flask import abort, Response

import openet.core.utils as utils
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
END_DAY_OFFSET = 4
TODAY_DT = datetime.now(timezone.utc)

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
    ee.Initialize(
        credentials, project=project_id, opt_url='https://earthengine-highvolume.googleapis.com'
    )


def gridmet_daily_soil_ke_asset_export(
        tgt_dt,
        spinup_days=24,
        overwrite_flag=False,
):
    """

    Parameters
    ----------
    tgt_dt : datetime
    spinup_days : int, optional
    overwrite_flag : bool, optional
        If True, overwrite existing assets (the default is False).

    Returns
    -------

    """
    logging.info(f'GRIDMET Daily Soil Water Balance Ke - {tgt_dt.strftime("%Y-%m-%d")}')
    # response = f'GRIDMET Daily Soil Water Balance Ke - {tgt_dt.strftime("%Y-%m-%d")}'

    asset_dt_fmt = '%Y%m%d'
    export_id = f'gridmet_daily_ke_{tgt_dt.strftime(asset_dt_fmt)}'
    asset_id = f'{ASSET_COLL_ID}/{tgt_dt.strftime(asset_dt_fmt)}'

    meteo_resample = 'bicubic'
    ke_max = 1.2

    # The OpenET version have the oceans masked
    fc_id = 'projects/openet/assets/soil/ancillary/gsmsoil_mu_a_fc_10cm_albers_100'
    wp_id = 'projects/openet/assets/soil/ancillary/gsmsoil_mu_a_wp_10cm_albers_100'
    field_capacity = ee.Image(fc_id).rename('fc')
    wilting_point = ee.Image(wp_id).rename('wp')

    geo_300m = [300, 0, -2356063.593079361, 0, -300, 1565755.9951210637]
    shape_300m = [15381, 9562]
    geo_100m = [100, 0, -2356063.593079361, 0, -100, 1565755.9951210637]
    # shape_100m = [46143, 28955]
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

    if not overwrite_flag and ee.data.getInfo(asset_id):
        logging.info(f'The asset already exists and overwrite is False')
        return f'{export_name} - The asset already exists and overwrite is False, skipping\n'
    # DEADBEEF - Switching to setting overwrite flag in toAsset call below
    # if ee.data.getInfo(asset_id):
    #     if overwrite_flag:
    #         try:
    #             ee.data.deleteAsset(asset_id)
    #         except Exception as e:
    #             return f'{export_id} - An error occurred while trying to '\
    #                    f'delete the existing asset, skipping\n{e}\n'
    #     else:
    #         return f'{export_id} - The asset already exists and overwrite '\
    #                f'is False, skipping\n'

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
            overwrite=overwrite_flag,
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
    if request_json and ('start' in request_json):
        start_date = request_json['start']
    elif request_args and ('start' in request_args):
        start_date = request_args['start']
    else:
        start_date = None

    if request_json and ('end' in request_json):
        end_date = request_json['end']
    elif request_args and ('end' in request_args):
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
    """Generate list of dates to process

    Parameters
    ----------
    start_dt : datetime
        Start date
    end_dt : datetime
        End date (inclusive)
    overwrite_flag : bool, optional
        If True, overwrite existing assets (the default is False)

    Returns
    -------
    List of datetimes

    """

    logging.debug('\nBuilding GRIDMET date list')
    logging.debug(f'  {start_dt.strftime("%Y-%m-%d")}')
    logging.debug(f'  {end_dt.strftime("%Y-%m-%d")}')

    task_id_re = re.compile('gridmet_daily_ke_(?P<date>\d{8})')

    # Figure out which asset dates need to be ingested
    # Start with a list of dates to check
    # logging.debug('\nBuilding Date List')
    test_dt_list = list(utils.date_range(start_dt, end_dt, skip_leap_days=False))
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
        for desc in utils.get_ee_tasks(states=['RUNNING', 'READY']).keys()
    ]
    task_dates = {
        datetime.strptime(m.group('date'), '%Y%m%d').strftime('%Y-%m-%d')
        for task_id in task_id_list
        for m in [task_id_re.search(task_id)] if m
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
        src_perm_dates = utils.get_info(
            src_date_coll.filterMetadata('status', 'equals', 'permanent')
            .aggregate_array('system:index')
        )
        src_prov_dates = utils.get_info(
            src_date_coll.filterMetadata('status', 'equals', 'provisional')
            .aggregate_array('system:index')
        )
        src_early_dates = utils.get_info(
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
        tgt_perm_dates = utils.get_info(
            tgt_date_coll.filterMetadata('status', 'equals', 'permanent')
            .aggregate_array('system:index')
        )
        tgt_prov_dates = utils.get_info(
            tgt_date_coll.filterMetadata('status', 'equals', 'provisional')
            .aggregate_array('system:index')
        )
        tgt_early_dates = utils.get_info(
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
    # logging.debug('')

    tgt_dt_list = []
    for test_dt in test_dt_list:
        test_date = test_dt.strftime('%Y%m%d')
        logging.debug(f'{test_date}')
        if test_date not in src_dates:
            logging.debug('  No source image available, skipping')
            continue
        elif overwrite_flag and (test_date in tgt_perm_dates):
            logging.debug('  Overwriting existing permanent target image')
        elif overwrite_flag and (test_date in tgt_prov_dates):
            logging.debug('  Overwriting existing provisional target image')
        elif test_date in tgt_perm_dates:
            logging.debug('  Permanent target already exists, skipping')
            continue
        elif (test_date in src_dates) and (test_date not in tgt_dates):
            logging.debug('  New image')
        elif ((test_date in src_perm_dates) and
                  ((test_date in tgt_prov_dates) or (test_date in tgt_early_dates))):
            logging.debug('  New permanent image, overwriting')
        elif (test_date in src_prov_dates) and (test_date in tgt_early_dates):
            logging.debug('  New provisional image, overwriting')
        # CGM - Uncomment to update all early images each time function is run
        # elif test_date in src_early_dates:
        #     logging.debug('  Early image, overwriting')
        else:
            logging.debug('  No updated image, skipping')
            continue

        tgt_dt_list.append(test_dt)

    return tgt_dt_list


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
            ready_task_count = len(utils.get_ee_tasks().keys())
            logging.debug(f'  Ready tasks: {ready_task_count}')
            if ready_task_count >= max_ready:
                logging.debug(f'  Pausing {delay_time} seconds')
                time.sleep(delay_time)
            else:
                logging.debug('  Continuing iteration')
                break

    return ready_task_count


def arg_parse():
    """"""
    parser = argparse.ArgumentParser(
        description='Export CONUS daily Ke assets',
        formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    parser.add_argument(
        '--start', type=utils.arg_valid_date, metavar='YYYY-MM-DD',
        default=(datetime(TODAY_DT.year, TODAY_DT.month, TODAY_DT.day) -
                 timedelta(days=START_DAY_OFFSET)).strftime('%Y-%m-%d'),
        help='Start date')
    parser.add_argument(
        '--end', type=utils.arg_valid_date, metavar='YYYY-MM-DD',
        default=(datetime(TODAY_DT.year, TODAY_DT.month, TODAY_DT.day) -
                 timedelta(days=END_DAY_OFFSET)).strftime('%Y-%m-%d'),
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
        '--key', type=utils.arg_valid_file, metavar='FILE',
        help='Earth Engine service account JSON key file')
    parser.add_argument(
        '--overwrite', default=False, action='store_true',
        help='Force overwrite of existing files')
    parser.add_argument(
        '--project', default=None,
        help='Google cloud project ID to use for GEE authentication')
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

    if args.key:
        logging.info(f'\nInitializing GEE using user key file: {args.key}')
        try:
            ee.Initialize(ee.ServiceAccountCredentials('_', key_file=args.key))
        except ee.ee_exception.EEException:
            raise Exception('Unable to initialize GEE using user key file')
    elif args.project:
        logging.info(f'\nInitializing Earth Engine using project credentials'
                     f'\n  Project ID: {args.project}')
        ee.Initialize(project=args.project)
    else:
        logging.info('\nInitializing Earth Engine using user credentials')
        ee.Initialize()

    ready_tasks = len(utils.get_ee_tasks().keys())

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
