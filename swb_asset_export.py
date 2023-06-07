import argparse
import datetime
import logging
import os
import pprint

import ee

import openet.core.utils as utils
from swb import daily_ke
# from openet.core.swb import daily_ke
# from openet.sims.interpolate import daily_ke

# TODO: Write the export tool name and version to the assets
# TOOL_NAME = 'swb_asset_export'
# # TOOL_NAME = os.path.basename(__file__)
TOOL_VERSION = '0.0.1'

# if 'FUNCTION_REGION' in os.environ:
#     # Assume code is deployed to a cloud function
#     logging.debug(f'\nInitializing GEE using application default credentials')
#     import google.auth
#     credentials, project_id = google.auth.default(
#         default_scopes=['https://www.googleapis.com/auth/earthengine']
#     )
#     ee.Initialize(credentials)

# logging.getLogger('earthengine-api').setLevel(logging.INFO)
# logging.getLogger('googleapiclient').setLevel(logging.ERROR)
logging.getLogger('requests').setLevel(logging.INFO)
logging.getLogger('urllib3').setLevel(logging.INFO)


def main(start_dt, end_dt, spinup_days=24, overwrite_flag=False, reverse_flag=False):
    """

    Parameters
    ----------
    start_dt : datetime
    end_dt : datetime
    spinup_days : int, optional
    overwrite_flag : bool, optional
        If True, overwrite existing assets (the default is False).
    reverse_flag : bool, optional
        If True, process dates in reverse order (the default is False).

    Returns
    -------

    """

    output_coll_id = f'projects/openet/soil/ke/gridmet/daily/v0'
    # output_coll_id = f'projects/openet/soil/ke/conus/gridmet/daily/v0'
    # CGM - Questions about naming
    # Will we ever have other CONUS versions using NLDAS, RTMA, etc?
    # Is "soil" the right general name for this top level folder
    # Starting with v0 until we can test a little,
    #   but probably should go with v1 to match GRIDMET reference ET version

    # TODO: Allow some or all of these to be set as function and CLI parameters
    et_reference_coll_id = 'projects/openet/reference_et/gridmet/daily'
    # et_reference_coll_id = 'projects/openet/reference_et/gridmet/daily/v1'
    et_reference_band = 'eto'
    precipitation_coll_id = 'IDAHO_EPSCOR/GRIDMET'
    precipitation_band = 'pr'
    meteo_resample = 'bicubic'
    ke_max = 1.2

    # Using the EEFlux soil assets
    fc_id = 'projects/eeflux/soils/gsmsoil_mu_a_fc_10cm_albers_100'
    wp_id = 'projects/eeflux/soils/gsmsoil_mu_a_wp_10cm_albers_100'
    field_capacity = ee.Image(fc_id).rename('fc')
    wilting_point = ee.Image(wp_id).rename('wp')
    # Mask out the nodata ocean pixels
    field_capacity = field_capacity.updateMask(field_capacity.gt(-1))
    wilting_point = wilting_point.updateMask(wilting_point.gt(-1))
    # # Setting the mask value to 0 instead of -1
    # #   will mask out all the inland water pixels and some land pixels
    # field_capacity = field_capacity.updateMask(field_capacity.gt(0))
    # wilting_point = wilting_point.updateMask(wilting_point.gt(0))

    # # The OpenET version have the oceans masked
    # fc_id = 'projects/openet/soil/gsmsoil_mu_a_fc_10cm_albers_100'
    # wp_id = 'projects/openet/soil/gsmsoil_mu_a_wp_10cm_albers_100'
    # field_capacity = ee.Image(fc_id).rename('fc')
    # wilting_point = ee.Image(wp_id).rename('wp')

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

    asset_dt_fmt = '%Y%m%d'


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

    if not ee.data.getInfo(output_coll_id):
        logging.info(f'\nExport collection does not exist and will be built'
                     f'\n  {output_coll_id}')
        input('Press ENTER to continue')
        ee.data.createAsset({'type': 'IMAGE_COLLECTION'}, output_coll_id)

    output_coll = ee.ImageCollection(output_coll_id)
    asset_id_list = [
        f'{output_coll_id}/{image_id}'
        for image_id in output_coll.aggregate_array('system:index').getInfo()
    ]

    # Compute each date separately
    for tgt_dt in sorted(utils.date_range(start_dt, end_dt), reverse=reverse_flag):
        logging.info(f'{tgt_dt.strftime("%Y-%m-%d")}')

        # export_id = '{}_{}'.format(
        #     output_coll_id.replace('projects/openet/', '').replace('/', '_'),
        #     tgt_dt.strftime(asset_dt_fmt)
        # )
        export_id = f'daily_ke_{tgt_dt.strftime(asset_dt_fmt)}'
        asset_id = f'{output_coll_id}/{tgt_dt.strftime(asset_dt_fmt)}'

        if asset_id in asset_id_list:
            if overwrite_flag:
                logging.info(f'  Asset already exists, removing')
                ee.data.deleteAsset(asset_id)
            else:
                logging.info(f'  Asset already exists, skipping')
                continue

        ke_start_dt = tgt_dt - datetime.timedelta(days=spinup_days)
        ke_end_dt = tgt_dt + datetime.timedelta(days=1)
        # Note, the precipitation collection needs one extra day on the end
        ppt_end_dt = tgt_dt + datetime.timedelta(days=2)
        logging.debug(f'  Start: {ke_start_dt.strftime("%Y-%m-%d")}')
        logging.debug(f'  End:   {ke_end_dt.strftime("%Y-%m-%d")} (exclusive)')

        eto_coll = ee.ImageCollection(et_reference_coll_id)\
            .filterDate(ke_start_dt.strftime("%Y-%m-%d"), ke_end_dt.strftime("%Y-%m-%d"))\
            .select([et_reference_band], ['et_reference'])

        ppt_coll = ee.ImageCollection(precipitation_coll_id)\
            .filterDate(ke_start_dt.strftime("%Y-%m-%d"), ppt_end_dt.strftime("%Y-%m-%d"))\
            .select([precipitation_band], ['precipitation'])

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
        ke_img = ke_img.setDefaultProjection(crs, geo_100m)\
            .reduceResolution(ee.Reducer.mean(), False, 65000)\
            .reproject(crs, geo_300m).updateMask(1)

        # CGM - Tried doing something similar with just setting resample
        #   but output didn't look right
        # ke_img = ke_img.setDefaultProjection(crs, geo_100m)
        #     .resample('bicubic').reproject(crs, geo_300m)

        # # Might want to add a little bit more smoothing to the output image
        # # Check if this needs an extra reproject call (probably not)
        # ke_img = ke_img.focalMean({radius: 1.5, units: 'pixels'})

        # Build the properties dictionary
        properties = {
            'date_ingested': datetime.datetime.today().strftime('%Y-%m-%d'),
            'et_reference_source': et_reference_coll_id,
            'et_reference_resample': meteo_resample,
            'field_capacity_source': fc_id,
            'wilting_point_source': wp_id,
            'precipitation_source': precipitation_coll_id,
            'precipitation_resample': meteo_resample,
            'spinup_days': spinup_days,
            # 'swb_verison':
            'tool_version': TOOL_VERSION,
        }

        # Set the GRIDMET status property
        if 'gridmet' in et_reference_coll_id.lower():
            try:
                gridmet_status = eto_coll.aggregate_histogram('status').getInfo()
            except Exception as e:
                logging.warning('  Could not get gridmet status, skipping')
                continue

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
            # logging.error('unhandled exception ')
            continue

        logging.info(f'  Starting export task')
        try:
            task.start()
        except Exception as e:
            logging.exception(e)
            continue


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
        '--start', type=utils.arg_valid_date, metavar='YYYY-MM-DD', default=None,
        help='Start date')
    parser.add_argument(
        '--end', type=utils.arg_valid_date, metavar='YYYY-MM-DD', default=None,
        help='End date (inclusive)')
    parser.add_argument(
        '--spinup', default=24, type=int,
        help='Number of extra days to include at the beginning for model spinup')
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
        # import json
        # with open(args.key, 'r') as key_f:
        #     key_json = json.load(key_f)
        # pprint.pprint(key_json)
        try:
            ee.Initialize(
                ee.ServiceAccountCredentials('_', key_file=args.key),
                # ee.ServiceAccountCredentials(key_json['client_email'], key_file=args.key),
                # project=key_json['project_id'],
            )
        except ee.ee_exception.EEException:
            raise Exception('Unable to initialize GEE using user key file')
    else:
        logging.info('\nInitializing Earth Engine using user credentials')
        ee.Initialize()

    main(
        start_dt=args.start, end_dt=args.end, spinup_days=args.spinup,
        overwrite_flag=args.overwrite, reverse_flag=args.reverse
    )
