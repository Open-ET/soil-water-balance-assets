import datetime
import logging
import pprint

import ee
import pytest
import openet.core.utils as utils

import swb

ee.Initialize()

ETO_COLL = ee.ImageCollection('projects/openet/reference_et/gridmet/daily')
ETO_BAND = 'eto'
PPT_COLL = ee.ImageCollection('IDAHO_EPSCOR/GRIDMET')
PPT_BAND = 'pr'
START_DATE = '2021-02-01'
END_DATE = '2021-03-01'   # exclusive
NEXT_DATE = '2021-03-02'  # exclusive
TEST_POINT = (-119.44252382373145, 36.04047742246546)
# Nodata point
# TEST_POINT = (-121.6972, 45.3749)


# def test_Image_calculate_variables_valueerror():
#     """Test if a valueerror is raised for invalid """
#     with pytest.raises(ValueError):
#         utils.getinfo(default_image_obj().calculate(['FOO']))


def test_daily_ke():
    eto_coll = ETO_COLL.filterDate(START_DATE, END_DATE).select([ETO_BAND])
    ppt_coll = PPT_COLL.filterDate(START_DATE, NEXT_DATE).select([PPT_BAND])
    # eto = utils.point_coll_value(eto_coll, TEST_POINT, scale=10)
    # ppt = utils.point_coll_value(ppt_coll, TEST_POINT, scale=10)
    # pprint.pprint(eto)
    # pprint.pprint(ppt)

    field_capacity = ee.Image('projects/eeflux/soils/gsmsoil_mu_a_fc_10cm_albers_100').rename('fc')
    wilting_point = ee.Image('projects/eeflux/soils/gsmsoil_mu_a_wp_10cm_albers_100').rename('wp')

    # field_capacity = field_capacity.updateMask(field_capacity.gt(-1))
    # wilting_point = wilting_point.updateMask(wilting_point.gt(-1))
    field_capacity = field_capacity.updateMask(field_capacity.gt(0))
    wilting_point = wilting_point.updateMask(wilting_point.gt(0))
    # nodata_point = ee.Geometry.Point(-112.718, 42.9603)
    # print(field_capacity.reduceRegion(ee.Reducer.first(), nodata_point, 10).getInfo())
    # print(wilting_point.reduceRegion(ee.Reducer.first(), nodata_point, 10).getInfo())

    output_coll = swb.daily_ke(
        et_reference=eto_coll,
        precipitation=ppt_coll,
        field_capacity=field_capacity,
        wilting_point=wilting_point,
        # ke_max=1.2,
        et_reference_band=ETO_BAND,
        precipitation_band=PPT_BAND,
        # field_capacity_band=None,
        # wilting_point=None,
        # **kwargs
        )
    output = utils.point_coll_value(output_coll.select(['ke']), TEST_POINT, scale=10)
    pprint.pprint(output)
    assert output['ke'][END_DATE] >= 0


# TODO: Add test to check if ke_max works
# TODO: Add check to see if not setting et_reference_band works
# TODO: Add check to see if not setting et_reference_band defaults to first band
# TODO: Test that setting an invalid resampling method raises a valueerror
# TODO: Test that the field_capacity and wilting_point can be ee.Images, image IDs, floats
#   Also check for ee.Numbers but this is not supported yet
#   Check what happens if the image ID is not 'users/' or 'projects/'
