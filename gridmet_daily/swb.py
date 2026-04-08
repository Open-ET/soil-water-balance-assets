import ee

# import openet.core.utils as utils
# from . import utils


def daily_ke(
        et_reference,
        precipitation,
        field_capacity='projects/openet/assets/soil/ancillary/gsmsoil_mu_a_fc_10cm_albers_100',
        wilting_point='projects/openet/assets/soil/ancillary/gsmsoil_mu_a_wp_10cm_albers_100',
        ke_max=1.2,
        resample_method=None,
        et_reference_band=None,
        precipitation_band=None,
        # crs=None,
        # transform=None,
        # field_capacity_band=None,
        # wilting_point_band=None,
        # **kwargs
):
    """Compute daily Ke values by simulating evaporable zone water balance

    Parameters
    ----------
    et_reference : ee.Image
        Collection of daily reference ET images.
    precipitation : ee.ImageCollection, str
        Collection of daily precipitation images.
    field_capacity : ee.Image, str, float
        Soil field capacity.  Values should be in the range [0, 100].
        The default is the OpenET field capacity asset.
    wilting_point : ee.Image, str, float
        Soil permanent wilting point.  Values should be in the range [0, 100].
        The default is the OpenET wilting point asset.
    ke_max : float, optional
        Maximum Ke, 1.2 for a grass reference and 1.0 for an alfalfa reference.
        The default is 1.2.
    resample_method : {"bicubic", "bilinear"}, optional
        Resampling method applied to the et_reference and precipitation images.
        The default is None which will default to a nearest neighbor approach.
    et_reference_band : str, optional
        Reference ET band name in the et_reference image collection.
        If not set the first band in the collection will be used.
    precipitation_band : str, optional
        Precipitation band name in the precipitation image collection.
        If not set the first band in the collection will be used.

    Returns
    -------
    ee.ImageCollection

    """

    # TODO: Restructure as class and move all of this input checking into class init

    # Parse the Field Capacity input
    # if utils.is_number(field_capacity):
    if is_number(field_capacity):
        # Interpret numbers as constant images
        field_capacity = ee.Image.constant(field_capacity).rename(['fc'])
    elif (type(field_capacity) is str and
          (field_capacity.lower().startswith('projects/') or
           field_capacity.lower().startswith('users/'))):
        # Interpret strings as the image ID
        # Use the first band if one is not explicitly set
        field_capacity = ee.Image(field_capacity)
        # if field_capacity_band:
        #     field_capacity = field_capacity.select([field_capacity_band], ['fc'])
        # else:
        #     field_capacity = field_capacity.select([0], ['fc'])
    elif isinstance(field_capacity, ee.computedobject.ComputedObject):
        pass
        # CGM - Does this need an explicit cast?
        # field_capacity = ee.Image(field_capacity)
        # if field_capacity_band:
        #     field_capacity = field_capacity.select([field_capacity_band], ['fc'])
        # else:
        #     field_capacity = field_capacity.select([0], ['fc'])
    else:
        raise ValueError(f'Unsupported field_capacity: {field_capacity}')
    # TODO: Add check to see if input is an ee.Number
    # elif ee.ee_types.isNumber(field_capacity):
    #     field_capacity = field_capacity

    # Parse the wilting point input
    # if utils.is_number(wilting_point):
    if is_number(wilting_point):
        # Interpret numbers as constant images
        wilting_point = ee.Image.constant(wilting_point).rename(['wp'])
    # TODO: Add additional check for .startswith('users/')
    elif (type(wilting_point) is str and
          (wilting_point.lower().startswith('projects/') or
           wilting_point.lower().startswith('users/'))):
        # Interpret strings as the image ID
        wilting_point = ee.Image(wilting_point)
        # if wilting_point_band:
        #     wilting_point = wilting_point.select([wilting_point_band], ['wp'])
        # else:
        #     wilting_point = wilting_point.select([0], ['wp'])
    elif isinstance(wilting_point, ee.computedobject.ComputedObject):
        pass
        # CGM - Does this need an explicit cast?
        # wilting_point = ee.Image(wilting_point)
        # if wilting_point_band:
        #     wilting_point = wilting_point.select([wilting_point_band], ['wp'])
        # else:
        #     wilting_point = wilting_point.select([0], ['wp'])
    else:
        raise ValueError(f'Unsupported wilting_point: {wilting_point}')

    # Check if the resample method is supported/valid
    # Convert "nearest" to None instead of erroring
    if resample_method:
        if resample_method.lower() == 'nearest':
            resample_method = None
        elif resample_method.lower() not in ['bilinear', 'bicubic']:
            raise ValueError(f'Unsupported resample method: {resample_method.lower()}')

    # # Resample the field capacity and wilting point images
    # if resample is not None:
    #     if resample.lower() not in ['bilinear', 'bicubic', 'nearest']:
    #         raise ValueError(f'Unsupported resample method: {resample}')
    #     field_capacity = field_capacity.resample(resample.lower())
    #     wilting_point = wilting_point.resample(resample.lower())
    #
    # # Reproject the field capacity and wilting point images
    # if projection and transform:
    #     # TODO: Add additional error checking on the projection and transform
    #     field_capacity = field_capacity.reproject(projection, transform)
    #     wilting_point = wilting_point.reproject(projection, transform)

    if not et_reference_band:
        et_reference_band = 0
    # TODO: Check if the et_reference_band is in the collection
    # elif et_reference_band:

    if not precipitation_band:
        precipitation_band = 0
    # TODO: Check if the precipitation_band is in the collection
    # elif precipitation_band:

    # TODO: Should there be logic to set the ke_max for common eto/etr band names?

    #### Begin calculation

    # Available water content (mm)
    awc = field_capacity.subtract(wilting_point)

    # CGM - This is not used in the function anywhere
    # Fraction of wetting
    # Setting to 1 for now (precip), but could be lower for irrigation
    # frac_wet = ee.Image(1)

    # Depth of evaporable zone
    # Set to 10 cm
    z_e = 0.1

    # Total evaporable water (mm)
    # Allen et al. 1998 eqn 73
    #   tew = 10 * (fc - 0.5 * wp) * z_e
    tew = wilting_point.multiply(-0.5).add(field_capacity).multiply(10).multiply(z_e)
    # tew = field_capacity.expression(
    #     '10 * (b() - 0.5 * wp) * z_e', {'wp': wilting_point, 'z_e': z_e}
    # )

    # Readily evaporable water (mm)
    # rew = 0.8 + 54.4 * awc / 100
    rew = awc.multiply(54.4 / 100.0).add(0.8)
    # rew = awc.expression('0.8 + 54.4 * b() / 100')
    rew = rew.where(rew.gt(tew), tew)

    # Coefficients for skin layer retention, Allen (2011)
    # CGM - Reordered calculations below to avoid needing ee objects here
    c0 = 0.8
    c1 = (1 - c0) * 2.0
    # c0 = ee.Image(0.8)
    # c1 = c0.expression('2 * (1 - b())')
    # c1 = c0.multiply(-1).add(1).multiply(2)

    # Fraction of precip that evaporates today vs tomorrow, Allen (2011)
    # CGM - Reordered calculations below to avoid needing ee objects here
    fb = 0.5
    # fb = ee.Number(0.5)
    # fb = ee.Image(0.5)

    # Assume soil is at field capacity to start
    # i.e. depletion = 0
    # c_eff = c0 + c1 * (1 - init_de / rew)
    init_de = tew.select([0], ['de'])
    init_de_rew = rew.select([0], ['de_rew'])
    # init_de = ee.Image(ee.Image(0.0).select([0], ['de']))
    # init_de_rew = ee.Image(ee.Image(0.0).select([0], ['de_rew']))
    init_c_eff = (
        init_de.divide(tew).multiply(-1).add(1).multiply(c1).add(c0)
        .min(1).rename('c_eff')
    )
    # init_c_eff = (
    #     init_de.expression("C0 + C1 * (1 - b() / TEW)", {'C0': c0, 'C1': c1, 'TEW': tew})
    #     .min(1).select([0], ['c_eff'])
    # )

    # Create list to hold water balance rasters when iterating over collection
    # Doesn't seem like you can create an empty list in ee?
    init_img = ee.Image([init_de, init_de_rew, init_c_eff])
    init_img_list = ee.ImageCollection([init_img]).toList(1)
    # init_img_list = ee.List([init_img])

    # Convert interp collection to list
    interp_list = et_reference.toList(et_reference.size())
    # CGM - Is the list guaranteed to have the right order?
    #   (Seems to be fine in initial testing.)
    #interp_list = interp_list.sort(ee.List(['system:index']))

    # Perform daily water balance
    def water_balance_step(img, wb_coll):

        prev_img = ee.Image(ee.List(wb_coll).get(-1))
        de_prev = prev_img.select('de')
        de_rew_prev = prev_img.select('de_rew')
        c_eff_prev = prev_img.select('c_eff')

        curr_img = ee.Image(img)
        curr_date = curr_img.date()
        et_ref = curr_img.select([et_reference_band])

        # Make precip image with bands for today and tomorrow
        # CGM - This approach will only work if ETo and PPT both start at the same time
        #   It would probably be better to convert the times to 0 UTC times
        #   or change the filtering or joining to be based on the date string
        # CGM - Is it safe to assume the precipitation collection only has one band
        #   at this point or do we need to make the .select([precipitation_band]) call?
        # CGM - Added the max(0) since it seemed like GRIDMET PPT can be negative
        ppt_curr = (
            precipitation
            .filterDate(curr_date, curr_date.advance(1, 'day'))
            .first()
            .select([precipitation_band])
            .max(0)
        )
        ppt_next = (
            precipitation
            .filterDate(curr_date.advance(1, 'day'), curr_date.advance(2, 'day'))
            .first()
            .select([precipitation_band])
            .max(0)
        )
        # # CGM - This the filtering in the sims interpolate code
        # #   The daily reference ET collection was built to the Landsat images
        # #   so we needed to select the current image by filtering to the previous day
        # #   since the Landsat image time is ~18 UTC but the precip start time
        # #   is 0 UTC or 6 UTC (for GRIDMET)
        # ppt_curr = precipitation.filterDate(curr_date.advance(-1, 'day'), curr_date).first()
        # ppt_next = precipitation.filterDate(curr_date, curr_date.advance(1, 'day')).first()

        if resample_method:
            et_ref = et_ref.resample(resample_method)
            ppt_curr = ppt_curr.resample(resample_method)
            ppt_next = ppt_next.resample(resample_method)
        # if crs and transform:
        #     et_ref = et_ref.reproject(crs, transform)
        #     ppt_curr = ppt_curr.reproject(crs, transform)
        #     ppt_next = ppt_next.reproject(crs, transform)

        # Fraction of day stage 1 evap
        # Allen 2011, eq 12
        # ft = (rew - de_rew_prev) / (ke_max * eto)
        ft = (
            rew.subtract(de_rew_prev).divide(ke_max).divide(et_ref)
            .clamp(0.0, 1.0)
            .rename('ft')
        )
        # ft = rew\
        #     .expression(
        #         '(b() - de_rew_prev) / (ke_max * eto)',
        #         {
        #             'de_rew_prev': de_rew_prev,
        #             'rew': rew,
        #             'ke_max': ke_max,
        #             'eto': et_ref
        #         })\
        #     .clamp(0.0, 1.0).rename('ft')

        # Soil evap reduction coeff, FAO 56
        # kr = (tew - de_prev) / (tew - rew)
        kr = (
            tew.subtract(de_prev).divide(tew.subtract(rew))
            .clamp(0.0, 1.0)
            .rename('kr')
        )
        # kr = tew \
        #     .expression("(b() - de_prev) / (b() - rew)", {'de_prev': de_prev, 'rew': rew}) \
        #     .clamp(0.0, 1.0).rename('kr')

        # Soil evap coeff, FAO 56
        # ke = (ft + (1 - ft) * kr) * ke_max
        # CGM - Swapped order of operations so that "1-ft" is "ft*(-1)+1"
        #   to avoid using a constant image and filling nodata
        ke = ft.multiply(-1).add(1).multiply(kr).add(ft).multiply(ke_max).rename('ke')
        # ke = ft \
        #     .expression("(b() + (1 - b()) * kr) * ke_max", {'kr': kr, 'ke_max': ke_max}) \
        #     .rename('ke')

        # ETe - soil evaporation
        ete = ke.multiply(et_ref).rename('ete')

        # Depletion, FAO 56
        # CGM - Rearranged to simplify calc and avoid using a constant image and filling nodata
        # de_prev - (fb * ppt_next + (1 - fb) * ppt_curr) + ete
        # de_prev = ((fb - 1) * ppt_curr) - (fb * ppt_next) + de_prev + ete
        de = (
            ppt_curr.multiply(fb - 1)
            .subtract(ppt_next.multiply(fb))
            .add(de_prev)
            .add(ete)
            .rename('de')
        )
        # de = de_prev \
        #     .subtract(fb.multiply(ppt_next).add(ee.Image(1).subtract(fb).multiply(ppt_curr))) \
        #     .add(ete) \
        #     .select([0], ['de'])

        # Can't have negative depletion
        de = de.min(tew).max(0)

        # Stage 1 depletion (REW)
        # Allen 2011
        # CGM - Rearranged to simplify calc and avoid using a constant image and filling nodata
        # de_rew = (de_rew_prev - ((fb * ppt_next + (1 - fb) * ppt_curr) * c_eff_prev) + ete
        # de_rew = ((fb - 1) * ppt_curr - fb * ppt_next) * c_eff_prev + de_rew_prev + ete
        de_rew = (
            ppt_curr.multiply(fb - 1)
            .subtract(ppt_next.multiply(fb))
            .multiply(c_eff_prev)
            .add(de_rew_prev)
            .add(ete)
            .rename('de_rew')
        )
        # de_rew = de_rew_prev\
        #     .subtract(
        #         fb.multiply(ppt_next)
        #         .add(ee.Image(1).subtract(fb).multiply(ppt_curr))
        #         .multiply(c_eff_prev)
        #     ) \
        #     .add(ete) \
        #     .rename(['de_rew'])

        # Can't have negative depletion
        de_rew = de_rew.min(rew).max(0)

        # Efficiency of skin layer
        # Allen 2011, eq 15
        # c_eff = c0 + c1 * (1 - de / tew)
        c_eff = (
            de.divide(tew).multiply(-1).add(1).multiply(c1).add(c0)
            .min(1).rename(['c_eff'])
        )
        # c_eff = de \
        #     .expression("c0 + c1 * (1 - b() / tew)", {'c0': c0, 'c1': c1, 'tew': tew}) \
        #     .min(1) \
        #     .select([0], ['c_eff'])

        # Make image to add to list
        new_day_img = ee.Image(
            curr_img.addBands(
                ee.Image([
                    de, de_rew, c_eff, ke, kr, ft, de_prev, ete, ppt_curr.rename('precip')
                ]),
                overwrite=True
            )
        )

        return ee.List(wb_coll).add(new_day_img)

    # Run the water balance calculations
    daily_coll = interp_list.iterate(water_balance_step, init_img_list)

    # Remove empty first day
    daily_coll = ee.List(daily_coll).slice(1, ee.List(daily_coll).size())
    daily_coll = ee.ImageCollection.fromImages(daily_coll)

    return daily_coll


def is_number(x):
    try:
        float(x)
        return True
    except (NameError, TypeError) as error:
        return False
