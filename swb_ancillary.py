import argparse
import logging

import ee


def main(overwrite_flag=False):

    logging.info('SWB Ancillary Assets')

    fc_orig_id = 'projects/eeflux/soils/gsmsoil_mu_a_fc_10cm_albers_100'
    wp_orig_id = 'projects/eeflux/soils/gsmsoil_mu_a_wp_10cm_albers_100'
    # awc_orig_id = 'projects/eeflux/soils/gsmsoil_mu_a_awc_10cm_albers_100'

    fc_100m_id = 'projects/openet/assets/soil/ancillary/gsmsoil_mu_a_fc_10cm_albers_100'
    wp_100m_id = 'projects/openet/assets/soil/ancillary/gsmsoil_mu_a_wp_10cm_albers_100'
    # awc_100m_id = 'projects/openet/assets/soil/ancillary/gsmsoil_mu_a_awc_10cm_albers_100'

    # fc_300m_id = 'projects/openet/assets/soil/ancillary/gsmsoil_mu_a_fc_10cm_albers_300'
    # wp_300m_id = 'projects/openet/assets/soil/ancillary/gsmsoil_mu_a_wp_10cm_albers_300'
    # awc_300m_id = 'projects/openet/assets/soil/ancillary/gsmsoil_mu_a_awc_10cm_albers_300'

    # fc_smooth_id = 'projects/openet/assets/soil/ancillary/gsmsoil_mu_a_fc_10cm_albers_300_smooth'
    # wp_smooth_id = 'projects/openet/assets/soil/ancillary/gsmsoil_mu_a_wp_10cm_albers_300_smooth'
    # awc_smooth_id = 'projects/openet/assets/soil/ancillary/gsmsoil_mu_a_awc_10cm_albers_300_smooth'

    # dim_300m = [15381, 9562]
    # geo_300m = [300, 0, -2356063.593079361, 0, -300, 1565755.9951210637]
    dim_100m = [46143, 28955]
    geo_100m = [100, 0, -2356063.593079361, 0, -100, 1565755.9951210637]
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

    ee.Initialize()

    # First copy the EEFlux assets to OpenET and set the oceans to nodata
    logging.info('\nCopy 100m and set nodata')

    fc_orig = ee.Image(fc_orig_id)
    wp_orig = ee.Image(wp_orig_id)
    fc_100m = fc_orig.updateMask(fc_orig.gt(-1))
    wp_100m = wp_orig.updateMask(wp_orig.gt(-1))
    # awc_100m = fc_100m.subtract(wp_100m)

    # if overwrite_flag:
    #     logging.info('\nRemoving existing assets\n')
    #     if ee.data.getInfo(fc_100m_id):
    #         ee.data.deleteAsset(fc_100m_id)
    #     if ee.data.getInfo(wp_100m_id):
    #         ee.data.deleteAsset(wp_100m_id)
    #     if ee.data.getInfo(awc_100m_id):
    #         ee.data.deleteAsset(awc_100m_id)

    if not ee.data.getInfo(fc_100m_id):
        logging.info('Field Capacity')
        task = ee.batch.Export.image.toAsset(
            fc_100m.rename('fc'), assetId=fc_100m_id,
            description=fc_100m_id.split('/')[-1], dimensions=dim_100m,
            crs=crs, crsTransform=f'[{",".join(map(str, geo_100m))}]',
            maxPixels=int(1E10),
        )
        task.start()

    if not ee.data.getInfo(wp_100m_id):
        logging.info('Wilting Point')
        task = ee.batch.Export.image.toAsset(
            wp_100m.rename('wp'), assetId=wp_100m_id,
            description=wp_100m_id.split('/')[-1], dimensions=dim_100m,
            crs=crs, crsTransform=f'[{",".join(map(str, geo_100m))}]',
            maxPixels=int(1E10),
        )
        task.start()

    # if not ee.data.getInfo(awc_100m_id):
    #     logging.info('AWC')
    #     task = ee.batch.Export.image.toAsset(
    #         awc_100m.rename('awc'), assetId=awc_100m_id,
    #         description=awc_100m_id.split('/')[-1], dimensions=dim_100m,
    #         crs=crs, crsTransform=f'[{",".join(map(str, geo_100m))}]',
    #         maxPixels=int(1E10),
    #     )
    #     task.start()

    # # CGM - Then generate the 300m versions
    # logging.info('\n100m to 300m')
    # fc_100m = ee.Image(fc_100m_id)
    # wp_100m = ee.Image(wp_100m_id)
    # awc_100m = ee.Image(awc_100m_id)
    #
    # # # Using a bicubic or bilinear resample has a pretty similar result to the
    # # #   reduceResolution call below since we are only going from 100 to 300m
    # # fc_100m = fc_100m.resample('bicubic').reproject(crs, geo_300m)
    # # wp_100m = wp_100m.resample('bicubic').reproject(crs, geo_300m)
    # # awc_100m = awc_100m.resample('bicubic').reproject(crs, geo_300m)
    #
    # # Aggregate pixels from 100m to the output transform/cellsize
    # # Call reproject to lock in calculation
    # fc_300m = fc_100m.reduceResolution(ee.Reducer.mean(), False, 65000)\
    #     .reproject(crs, geo_300m).updateMask(1)
    # wp_300m = wp_100m.reduceResolution(ee.Reducer.mean(), False, 65000)\
    #     .reproject(crs, geo_300m).updateMask(1)
    # awc_300m = awc_100m.reduceResolution(ee.Reducer.mean(), False, 65000)\
    #     .reproject(crs, geo_300m).updateMask(1)
    #
    # if overwrite_flag:
    #     logging.info('\nRemoving existing assets\n')
    #     if ee.data.getInfo(fc_300m_id):
    #         ee.data.deleteAsset(fc_300m_id)
    #     if ee.data.getInfo(wp_300m_id):
    #         ee.data.deleteAsset(wp_300m_id)
    #     if ee.data.getInfo(awc_300m_id):
    #         ee.data.deleteAsset(awc_300m_id)
    #
    # if not ee.data.getInfo(fc_300m_id):
    #     logging.info('Field Capacity')
    #     task = ee.batch.Export.image.toAsset(
    #         fc_300m.rename('fc'), assetId=fc_300m_id,
    #         description=fc_300m_id.split('/')[-1], dimensions=dim_300m,
    #         crs=crs, crsTransform=f'[{",".join(map(str, geo_300m))}]',
    #         maxPixels=int(1E10),
    #     )
    #     task.start()
    #
    # if not ee.data.getInfo(wp_300m_id):
    #     logging.info('Wilting Point')
    #     task = ee.batch.Export.image.toAsset(
    #         wp_300m.rename('wp'), assetId=wp_300m_id,
    #         description=wp_300m_id.split('/')[-1], dimensions=dim_300m,
    #         crs=crs, crsTransform=f'[{",".join(map(str, geo_300m))}]',
    #         maxPixels=int(1E10),
    #     )
    #     task.start()
    #
    # if not ee.data.getInfo(awc_300m_id):
    #     logging.info('AWC')
    #     task = ee.batch.Export.image.toAsset(
    #         awc_300m.rename('awc'), assetId=awc_300m_id,
    #         description=awc_300m_id.split('/')[-1], dimensions=dim_300m,
    #         crs=crs, crsTransform=f'[{",".join(map(str, geo_300m))}]',
    #         maxPixels=int(1E10),
    #     )
    #     task.start()
    #
    # logging.info('\nExtra Smoothing')
    # fc_300m = ee.Image(fc_300m_id)
    # wp_300m = ee.Image(wp_300m_id)
    # awc_300m = ee.Image(awc_300m_id)
    # fc_smooth = fc_300m.focalMean(radius=1.5, units='pixels')\
    #     .reproject(crs=crs, crsTransform=geo_300m).rename('fc')
    # wp_smooth = wp_300m.focalMean(radius=1.5, units='pixels')\
    #     .reproject(crs=crs, crsTransform=geo_300m).rename('wp')
    # awc_smooth = awc_300m.focalMean(radius=1.5, units='pixels')\
    #     .reproject(crs=crs, crsTransform=geo_300m).rename('awc')
    #
    # if overwrite_flag:
    #     logging.info('Removing existing assets\n')
    #     if ee.data.getInfo(fc_smooth_id):
    #         ee.data.deleteAsset(fc_smooth_id)
    #     if ee.data.getInfo(wp_smooth_id):
    #         ee.data.deleteAsset(wp_smooth_id)
    #     if ee.data.getInfo(awc_smooth_id):
    #         ee.data.deleteAsset(awc_smooth_id)
    #
    # if not ee.data.getInfo(fc_smooth_id):
    #     logging.info('Field Capacity')
    #     task = ee.batch.Export.image.toAsset(
    #         fc_smooth, assetId=fc_smooth_id,
    #         description=fc_smooth_id.split('/')[-1], dimensions=dim_300m,
    #         crs=crs, crsTransform=f'[{",".join(map(str, geo_300m))}]',
    #         maxPixels=int(1E10),
    #     )
    #     task.start()
    #
    # if not ee.data.getInfo(wp_smooth_id):
    #     logging.info('Wilting Point')
    #     task = ee.batch.Export.image.toAsset(
    #         wp_smooth, assetId=wp_smooth_id,
    #         description=wp_smooth_id.split('/')[-1], dimensions=dim_300m,
    #         crs=crs, crsTransform=f'[{",".join(map(str, geo_300m))}]',
    #         maxPixels=int(1E10),
    #     )
    #     task.start()
    #
    # if not ee.data.getInfo(awc_smooth_id):
    #     logging.info('AWC')
    #     task = ee.batch.Export.image.toAsset(
    #         awc_smooth, assetId=awc_smooth_id,
    #         description=awc_smooth_id.split('/')[-1], dimensions=dim_300m,
    #         crs=crs, crsTransform=f'[{",".join(map(str, geo_300m))}]',
    #         maxPixels=int(1E10),
    #     )
    #     task.start()


def arg_parse():
    """"""
    parser = argparse.ArgumentParser(
        description='SWB Ancillary Assets',
        formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    parser.add_argument(
        '--overwrite', default=False, action='store_true',
        help='Force overwrite of existing files')
    parser.add_argument(
        '--debug', default=logging.INFO, const=logging.DEBUG,
        help='Debug level logging', action='store_const', dest='loglevel')

    args = parser.parse_args()

    return args


if __name__ == '__main__':
    args = arg_parse()

    logging.basicConfig(level=args.loglevel, format='%(message)s')

    main(overwrite_flag=args.overwrite)
