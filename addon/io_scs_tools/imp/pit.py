# ##### BEGIN GPL LICENSE BLOCK #####
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU General Public License
# as published by the Free Software Foundation; either version 2
# of the License, or (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program; if not, write to the Free Software Foundation,
# Inc., 51 Franklin Street, Fifth Floor, Boston, MA 02110-1301, USA.
#
# ##### END GPL LICENSE BLOCK #####

# Copyright (C) 2013-2014: SCS Software
# Copyright (C) 2026: Michaleczeq

from ..utils import name as _name_utils
from ..utils import convert as _convert_utils
from ..utils.printout import (lprint, print_section)
from ..internals.structure import SectionData as _SectionData
from ..internals.containers import pix as _pix_container
from ..internals.containers.parsers import sii as _sii_parser
from ..internals.containers.parsers.mat_convert import (AttributeConverter, map_to_material)


def _get_header(pit_container):
    """Receives PIT container and returns all its Header properties in its own variables.
    For any item that fails to be found, it returns None."""
    format_version = source = f_type = f_name = source_filename = author = None
    for section in pit_container:
        if section.type == "Header":
            for prop in section.props:
                if prop[0] in ("", "#"):
                    pass
                elif prop[0] == "FormatVersion":
                    format_version = prop[1]
                elif prop[0] == "Source":
                    source = prop[1]
                elif prop[0] == "Type":
                    f_type = prop[1]
                elif prop[0] == "Name":
                    f_name = prop[1]
                elif prop[0] == "SourceFilename":
                    source_filename = prop[1]
                elif prop[0] == "Author":
                    author = prop[1]
                else:
                    lprint('\nW Unknown property in "Header" data: "%s"!', prop[0])
    return format_version, source, f_type, f_name, source_filename, author


def _get_global(pit_container):
    """Receives PIT container and returns all its Global properties in its own variables.
    For any item that fails to be found, it returns None."""
    look_count = variant_count = part_count = material_count = None
    for section in pit_container:
        if section.type == "Global":
            for prop in section.props:
                if prop[0] in ("", "#"):
                    pass
                elif prop[0] == "LookCount":
                    look_count = prop[1]
                elif prop[0] == "VariantCount":
                    variant_count = prop[1]
                elif prop[0] == "PartCount":
                    part_count = prop[1]
                elif prop[0] == "MaterialCount":
                    material_count = prop[1]
                else:
                    lprint('\nW Unknown property in "Global" data: "%s"!', prop[0])
    return look_count, variant_count, part_count, material_count


def _get_look(section):
    """Receives a Look section and returns its properties in its own variables.
    For any item that fails to be found, it returns None."""
    look_name = None
    for prop in section.props:
        if prop[0] in ("", "#"):
            pass
        elif prop[0] == "Name":
            look_name = prop[1]
        else:
            lprint('\nW Unknown property in "Look" data: "%s"!', prop[0])
    look_mat_settings = {}
    for sec in section.sections:
        if sec.type == "Material":
            mat_alias = mat_effect = mat_flags = attribute_count = texture_count = None
            attributes = {}
            textures = {}
            for sec_prop in sec.props:
                if sec_prop[0] in ("", "#"):
                    pass
                elif sec_prop[0] == "Alias":
                    mat_alias = sec_prop[1]
                elif sec_prop[0] == "Effect":
                    mat_effect = sec_prop[1]
                elif sec_prop[0] == "Flags":
                    mat_flags = sec_prop[1]
                elif sec_prop[0] == "AttributeCount":
                    attribute_count = sec_prop[1]
                elif sec_prop[0] == "TextureCount":
                    texture_count = sec_prop[1]
                else:
                    lprint('\nW Unknown property in "Look/Material" data: "%s"!', sec_prop[0])
                for sec_section in sec.sections:
                    if sec_section.type == "Attribute":
                        atr_format = atr_tag = atr_value = None
                        for sec_section_prop in sec_section.props:
                            if sec_section_prop[0] in ("", "#"):
                                pass
                            elif sec_section_prop[0] == "Format":
                                atr_format = sec_section_prop[1]
                            elif sec_section_prop[0] == "Tag":
                                atr_tag = sec_section_prop[1]
                            elif sec_section_prop[0] == "Value":
                                atr_value = sec_section_prop[1]
                            else:
                                lprint('\nW Unknown property in "Look/Material/Attribute" data: "%s"!', sec_section_prop[0])
                        attributes[atr_tag] = (atr_format, atr_value)
                    elif sec_section.type == "Texture":
                        txr_tag = txr_value = None
                        for sec_section_prop in sec_section.props:
                            if sec_section_prop[0] in ("", "#"):
                                pass
                            elif sec_section_prop[0] == "Tag":
                                txr_tag = sec_section_prop[1].split(":")[1]
                            elif sec_section_prop[0] == "Value":
                                txr_value = sec_section_prop[1]
                            else:
                                lprint('\nW Unknown property in "Look/Material/Texture" data: "%s"!', sec_section_prop[0])
                        textures[txr_tag] = txr_value
            if len(attributes) != attribute_count:
                lprint("W Attribute count in PIT file doesn't match its declaration!")
            if len(textures) != texture_count:
                lprint("W Texture count in PIT file doesn't match its declaration!")

            # Extra treatment for eut2.truckpaint shader
            #
            # 1. Ignoring flip flake flavor
            # Flavor was never been visually implemented in Blender as it doesn't effect exported mesh data.
            # This means we can "silently" ignore it on import as this flavor
            # should be used only trough paint-job definitions for player vehicles.
            #
            # 2. Ignoring aux attributes & paintjob textures
            # This has to be done in case none of colormask, airbrush and flipflake is enabled
            if mat_effect.startswith("eut2.truckpaint"):

                has_flipflake = mat_effect.find(".flipflake") != -1
                has_airbrush = mat_effect.find(".airbrush") != -1
                has_colormask = mat_effect.find(".colormask") != -1

                # now strip flipflake flavor string, remove flipflake related texture & report it
                if has_flipflake:

                    if mat_effect.find(".flipflakeuv") != -1:
                        mat_effect = mat_effect.replace(".flipflakeuv", "")
                    else:
                        mat_effect = mat_effect.replace(".flipflake", "")
                    if textures.pop("texture_flakenoise", None):
                        sec.remove_section("Texture", "Tag", r"^[\w\[\]]+:texture_flakenoise$")

                    lprint("W Flipflake flavor detected in material %r, ignoring it!", (mat_alias,))

                # remove aux attributes used in flipflake and colormask
                # NOTE: in reality flipflake also defines it, but as we are ignoring flipflake we don't have to test it here
                if not has_colormask or has_airbrush:

                    for attr in ("aux[5]", "aux[6]", "aux[7]"):
                        if attributes.pop(attr, None) is not None:
                            lprint("W Needless truckpaint attribute: %r in current material configuration inside material %r, ignoring it!",
                                   (attr, mat_alias))

                # remove aux[8] attribute & paintjob texture if none of airbrush or colormask mode is enabled
                # NOTE: in reality flipflake also defines it, but as we are ignoring flipflake we don't have to test it here
                if not has_airbrush and not has_colormask:

                    if attributes.pop("aux[8]", None) is not None:
                        lprint("W Needless truckpaint attribute: 'aux[8]' in current material configuration inside material %r, ignoring it!",
                               (mat_alias,))

                    if textures.pop("texture_paintjob", None) is not None:
                        sec.remove_section("Texture", "Tag", r"^[\w\[\]]+:texture_paintjob$")
                        lprint("W Needless truckpaint texture: 'texture_paintjob' in current material configuration inside material %r, ignoring it!",
                               (mat_alias,))

            # Extra treatment for outdated env_factor in eut2.glass & eut2.truckpaint shaders
            # This attribute is outdated and is not used anymore, but it is still present in many materials.
            if mat_effect.startswith("eut2.glass") or mat_effect.startswith("eut2.truckpaint"):
                # remove env_factor attribute
                if attributes.pop("env_factor", None) is not None:
                        lprint("W Needless attribute: 'env_factor' in current material configuration inside material %r, ignoring it!",
                               (mat_alias,))

            # Extra treatment for building shaders
            #
            # If night version of it is detected, switch it to day one.
            if mat_effect.startswith("eut2.building") and mat_effect.endswith(".night"):

                mat_effect = mat_effect.replace(".night", ".day")
                lprint("W Night version of building shader detected in material %r, switching it to day!", (mat_alias,))

            # Extra treatment for deprecated/removed/unsupported shaders/flavors/attributes
            #
            # If day/night version of "window" shader is detected, switch it to "lit".
            if mat_effect.startswith("eut2.window") and mat_effect.endswith((".day", ".night")):

                mat_effect = mat_effect.replace(".day", ".lit").replace(".night", ".lit")
                lprint("W Outdated Day/Night version of window shader detected in material %r, switching it to lit!", (mat_alias,))

            # If tsnmap16/tsnmapuv16 flavor is detected, switch it to "tsnmap/tsnmapuv
            if any(x in mat_effect for x in (".tsnmap16", ".tsnmapuv16")):
                
                mat_effect = mat_effect.replace(".tsnmap16", ".tsnmap").replace(".tsnmapuv16", ".tsnmapuv")
                lprint('W Outdated tsnmap16/tsnmapuv16 flavor detected in material %r, switching it to tsnmap/tsnmapuv!', (mat_alias,))

            # If day/night version of "eut2.billboard" shader is detected, remove "day/night" and in "night" case, switch to "eut2.billboard.lit"
            if mat_effect.startswith("eut2.billboard") and mat_effect.endswith((".day", ".night")):
                
                if mat_effect.endswith(".night"):
                    mat_effect = mat_effect.replace("billboard", "billboard.lit")
                    lprint("W Night version of billboard shader detected in material %r, switching it to lit!", (mat_alias,))
                else:
                    mat_effect = mat_effect.replace(".day", "")
                    lprint("W Day version of billboard shader detected in material %r, removing it from effect!", (mat_alias,))


            # Extra treatment for removed attributes not supported anymore
            #
            # If "diffuse" attribute in "eut2.decalshadow" shader is detected, remove it
            if mat_effect.startswith("eut2.decalshadow"):
                if attributes.pop("diffuse", None) is not None:
                    lprint("I Deprecated attribute: 'diffuse' in current material configuration inside material %r, ignoring it!",
                           (mat_alias,))

            # If "shininess" attribute in "eut2.light.tex" or "eut2.lightmap" shaders is detected, remove it
            if mat_effect.startswith("eut2.light.tex") or mat_effect.startswith("eut2.lightmap"):
                if attributes.pop("shininess", None) is not None:
                    lprint("I Deprecated attribute: 'shininess' in current material configuration inside material %r, ignoring it!",
                           (mat_alias,))


            # Extra temporary treatment for new attributes not supported in older material format used by BT
            #
            # If "diffuse_secondary" attribute is detected, remove it
            if attributes.pop("diffuse_secondary", None) is not None:
                lprint("I Unsupported attribute: 'diffuse_secondary' in current material configuration inside material %r, ignoring it!",
                       (mat_alias,))

            # If "is_dynamic_road" attribute is detected, remove it
            if attributes.pop("is_dynamic_road", None) is not None:
                lprint("W Unsupported attribute: 'is_dynamic_road' inside material %r, ignoring it! Material will not work as intended after export!",
                       (mat_alias,))

            # If "is_terrain_material" attribute is detected, remove it
            if attributes.pop("is_terrain_material", None) is not None:
                lprint("W Unsupported attribute: 'is_terrain_material' inside material %r, ignoring it! Material will not work as intended after export!",
                       (mat_alias,))

            look_mat_settings[mat_alias] = (mat_effect, mat_flags, attributes, textures, sec)

        elif sec.type == "AutoMat":
            mat_alias = mat_effect = None
            mat_flags = 0   # Not used - set to 0
            attributes = {}
            textures = {}

            # Extra treatment for AutoMat materials
            mat_index = mat_content = mat_umat_path = mat_umat_path_sec = None

            attribute_sections = {}
            texture_sections = []

            # TBA in future
            # inputs = {}
            # samplers = {}

            converter = AttributeConverter()

            for sec_prop in sec.props:
                if sec_prop[0] in ("", "#"):
                    pass
                elif sec_prop[0] == "Alias":
                    mat_alias = sec_prop[1]
                elif sec_prop[0] == "Index":
                    mat_index = sec_prop[1]
                elif sec_prop[0] == "Content":
                    mat_content = sec_prop[1]
                else:
                    lprint('\nW Unknown property in "Look/AutoMat" data: "%s"!', sec_prop[0])

            # DEBUG
            # lprint('D AutoMat CONTENT:\n%r', (mat_content,))

            # Check if Content is present
            if mat_content is None:
                lprint('E AutoMat material %r has no Content!', (mat_alias,))
                continue

            sii_units = _sii_parser.parse_string(mat_content)

            # Check if SII units were parsed successfully
            if sii_units is None:
                lprint('E Unable to parse Content of AutoMat material %r!', (mat_alias,))
                continue

            # XMAT to Format mapping for Material attributes
            input_format_map = {
                "xmat_input_f": "FLOAT",
                "xmat_input_f2": "FLOAT2",
                "xmat_input_f3": "FLOAT3",
                "xmat_input_f4": "FLOAT4",
                "xmat_input_int": "INT",
                "xmat_input_int2": "INT2",
                "xmat_input_str": "STRING",
            }

            numeric_input_types = {
                "xmat_input_f",
                "xmat_input_f2",
                "xmat_input_f3",
                "xmat_input_f4",
                "xmat_input_int",
                "xmat_input_int2",
            }

            vector_input_types = {
                "xmat_input_f2",
                "xmat_input_f3",
                "xmat_input_f4",
                "xmat_input_int2",
            }

            target_format_map = {
                1: "FLOAT",
                2: "FLOAT2",
                3: "FLOAT3",
                4: "FLOAT4",
            }

            # Process SII units and extract relevant data
            for unit in sii_units:
                # TODO: Do some validation for all xmats to check if attributes are correct
                # Generated on export
                if unit.type == "xmat_auto_header":
                    mat_effect = unit.get_prop("effect")
                    mat_umat_path = unit.get_prop("ref_umat_ufs_path")
                    mat_umat_path_sec = unit.get_prop("ref_umat_ufs_path_secondary")

                    lprint("D xmat_auto data:\n\t- EFFECT: %r\n\t- UMAT_PATH_1: %r\n\t- UMAT_PATH_2: %r", (mat_effect, mat_umat_path, mat_umat_path_sec))

                # Created manually (.umat) - used in "ref_umat_ufs_path"
                elif unit.type == "xmat_user_header":
                    mat_effect = unit.get_prop("effect")

                    lprint("D xmat_user data:\n\t- EFFECT: %r", (mat_effect,))

                # Old "Attribute" property
                elif unit.type.startswith("xmat_input_"):
                    input_name = unit.get_prop("name")
                    input_value = unit.get_prop("value")
                    input_locked = unit.get_prop("is_locked")

                    input_format = input_format_map[unit.type]

                    if unit.type in vector_input_types:
                        input_value = tuple(_convert_utils.string_to_number(value) for value in input_value)
                        input_value_count = len(input_value)
                    elif unit.type in numeric_input_types:
                        input_value = _convert_utils.string_to_number(input_value)
                        input_value_count = 1
                    else:
                        input_value_count = 1

                    is_locked = input_locked in (True, "true", "True")

                    converted = converter.effect_to_material(input_name, input_value)

                    if not isinstance(converted, list):
                        converted = [converted]

                    # Convert input values to old format and store them in converted_inputs
                    conversions = map_to_material.get(input_name)
                    for conversion_index, converted_item in enumerate(converted):
                        converted_name, converted_value = converted_item

                        if isinstance(converted_value, tuple):
                            converted_values = converted_value
                        else:
                            converted_values = (converted_value,)

                        # Set Attribute/Format based on name or value length if name is different (e.g. connected attributes)
                        if converted_name == input_name:
                            converted_format = input_format
                        else:
                            conversion = None

                            if conversions is not None:
                                if conversion_index < len(conversions):
                                    conversion = conversions[conversion_index]
                                elif len(conversions) == 1:
                                    conversion = conversions[0]

                            if (conversion is not None and input_value_count == conversion.value_count):
                                converted_format = input_format
                            elif conversion is not None:
                                converted_format = target_format_map.get(conversion.value_count, "FLOAT")
                            else:
                                converted_format = target_format_map.get(len(converted_values), "FLOAT")

                        attributes[converted_name] = (converted_format, converted_values)
                        attribute_section = attribute_sections.get(converted_name)

                        # Build SectionData for converted attributes
                        if attribute_section is None:
                            attribute_section = _SectionData("Attribute")
                            attribute_section.props.append(["Format", converted_format])
                            attribute_section.props.append(["Tag", converted_name])
                            attribute_section.props.append(["Value", converted_values])
                            attribute_sections[converted_name] = (attribute_section)

                        else:
                            for prop_index, prop in enumerate(attribute_section.props):
                                if prop[0] == "Format":
                                    attribute_section.props[prop_index] = ["Format", converted_format]
                                elif prop[0] == "Value":
                                    attribute_section.props[prop_index] = ["Value", converted_values]

                        if is_locked:
                            has_lock = any(prop[0] == "Lock" for prop in attribute_section.props)

                            if not has_lock:
                                attribute_section.props.append(["Lock", "True"])

                # Old "Texture" property
                elif unit.type == "xmat_sampler":
                    sampler_name = unit.get_prop("name")
                    sampler_value = unit.get_prop("value")
                    sampler_locked = unit.get_prop("is_locked")

                    if sampler_value.endswith(".tobj"):
                        sampler_value = sampler_value[:-5]

                    is_locked = sampler_locked in (True, "true", "True")

                    textures[sampler_name] = sampler_value

                    texture_section = _SectionData("Texture")
                    texture_section.props.append(["Tag", "texture[%d]:%s" % (len(texture_sections), sampler_name)])
                    texture_section.props.append(["Value", sampler_value])

                    if is_locked:
                        texture_section.props.append(["Lock", "True"])

                    texture_sections.append(texture_section)

                else:
                    lprint('\nW Unknown property in "Look/AutoMat/Content" data: "%s"!', unit.type)

            sec.type = "Material"
            sec.props = [
                ["Alias", mat_alias],
                ["Index", mat_index],
                ["Effect", mat_effect],
                ["Flags", mat_flags],
                ["RefUmatPath", mat_umat_path],
                ["RefUmatPathSecondary", mat_umat_path_sec],
                ["AttributeCount", len(attributes)],
                ["TextureCount", len(textures)]
                
            ]

            sec.sections = (list(attribute_sections.values()) + texture_sections)

            lprint("D AutoMat final EFFECT: %r", (mat_effect,))
            look_mat_settings[mat_alias] = (mat_effect, mat_flags, attributes, textures, sec)


    print("\n========== LOOK MATERIAL SETTINGS ==========")
    print("Look:", look_name)

    for material_alias, material_data in look_mat_settings.items():
        material_effect = material_data[0]
        material_flags = material_data[1]
        material_attributes = material_data[2]
        material_textures = material_data[3]
        material_section = material_data[4]

        print("\nMaterial alias:", material_alias)
        print("Effect:", repr(material_effect))
        print("Flags:", repr(material_flags))
        print("Attributes:", repr(material_attributes))
        print("Textures:", repr(material_textures))
        print("Section structure:")

        print_section(material_section, "    ")

    print("============================================\n")

    return look_name, look_mat_settings


def _get_variant(section):
    """Receives a Variant section and returns its properties in its own variables.
    For any item that fails to be found, it returns None."""
    variant_name = None
    variantparts = []
    for prop in section.props:
        if prop[0] in ("", "#"):
            pass
        elif prop[0] == "Name":
            variant_name = prop[1]
        else:
            lprint('\nW Unknown property in "Variant" data: "%s"!', prop[0])

    for sec in section.sections:
        if sec.type == "Part":
            part_name = None
            for sec_prop in sec.props:
                if sec_prop[0] in ("", "#"):
                    pass
                elif sec_prop[0] == "Name":
                    part_name = sec_prop[1]
                elif sec_prop[0] == "AttributeCount":
                    '''
                    NOTE: skipped for now as no data needs to be readed
                    attribute_count = sec_prop[1]
                    '''
                    pass
                else:
                    lprint('\nW Unknown property in "Variant/Part" data: "%s"!', sec_prop[0])

            var_part_format = var_part_tag = var_part_value = None
            for sec_section in sec.sections:
                if sec_section.type == "Attribute":
                    for sec_section_prop in sec_section.props:
                        if sec_section_prop[0] in ("", "#"):
                            pass
                        elif sec_section_prop[0] == "Format":
                            var_part_format = sec_section_prop[1]
                        elif sec_section_prop[0] == "Tag":
                            var_part_tag = sec_section_prop[1]
                        elif sec_section_prop[0] == "Value":
                            var_part_value = sec_section_prop[1]
                        else:
                            lprint('\nW Unknown property in "Variant/Part/Attribute" data: "%s"!', sec_section_prop[0])

                if var_part_format == "INT" and var_part_tag == "visible":
                    if var_part_value[0] == 1:
                        variantparts.append(_name_utils.tokenize_name(part_name))
                else:
                    lprint('D ---var_part_value: %s', (str(var_part_value),))
    return variant_name, variantparts


def load(filepath):
    """Enty point for importing PIT file

    :param filepath: filepath of PIT file
    :type filepath: str
    """
    print("\n************************************")
    print("**      SCS PIT Importer          **")
    print("**      (c)2014 SCS Software      **")
    print("************************************\n")

    ind = '    '
    pit_container = _pix_container.get_data_from_file(filepath, ind)

    # TEST PRINTOUTS
    # ind = '  '
    # for section in pit_container:
    # print('SEC.: "%s"' % section.type)
    # for prop in section.props:
    # print('%sProp: %s' % (ind, prop))
    # for data in section.data:
    # print('%sdata: %s' % (ind, data))
    # for sec in section.sections:
    # print_section(sec, ind)
    # print('\nTEST - Source: "%s"' % pit_container[0].props[1][1])
    # print('')

    # TEST EXPORT
    # path, file = os.path.splitext(filepath)
    # export_filepath = str(path + '_reex' + file)
    # result = pix_write.write_data(pit_container, export_filepath, ind, dump_level)
    # if result == {'FINISHED'}:
    # Print(dump_level, '\nI Test export succesful! The new file:\n  "%s"', export_filepath)
    # else:
    # Print(dump_level, '\nE Test export failed! File:\n  "%s"', export_filepath)

    # LOAD HEADER
    '''
    NOTE: skipped for now as no data needs to be readed
    (format_version, source, f_type, f_name, source_filename, author) = _get_header(pit_container, dump_level)
    '''

    # LOAD GLOBALS
    '''
    NOTE: skipped for now as no data needs to be readed
    (look_count, variant_count, part_count, material_count) = _get_global(pit_container, dump_level)
    '''

    # LOAD LOOKS AND VARIANTS
    loaded_looks = []
    loaded_variants = []
    for section in pit_container:
        if section.type == 'Look':
            look_name, look_mat_settings = _get_look(section)
            look_record = (look_name, look_mat_settings)
            loaded_looks.append(look_record)
        elif section.type == 'Variant':
            variant_name, variantparts = _get_variant(section)
            variant_record = (variant_name, variantparts)
            # variant_record = (getVariant(section))
            loaded_variants.append(variant_record)
            # loaded_variants.append((getVariant(section)))

    print("************************************")
    return {'FINISHED'}, loaded_variants, loaded_looks
