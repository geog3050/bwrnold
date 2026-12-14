"""Assignment 3: Spatial Overlays and Areal Interpolation.
Complete three functions using ArcPy and pathlib.Path. Prepare and project
copies before analysis; preserve inputs and avoid hardcoded paths or values.
Check input paths, geometry types, fields, coordinate systems, and output names.
Use try/except handling to catch and report errors.
Find and download census boundaries, a census/ACS numeric attribute, and roads (or another dataset with line geometry).
"""


def hawkid():
    return ["Ben Arnold", "bwrnold"]


# Problem 1 (20 points)
from pathlib import Path


def prepare_data(input_fc, output_geodatabase, out_coordinate_system,
                 join_table=None, join_field=None, value_field=None):
    infc = Path(input_fc)
    gdb = Path(output_geodatabase)
    if not gdb.exists():
        arcpy.management.CreateFileGDB(str(gdb.parent), gdb.name)

    baseName = arcpy.Describe(str(infc)).baseName
    outputfc = str(gdb / baseName)
    tempfc = arcpy.management.CopyFeatures(input_fc, str(gdb / (baseName + "_temp")))

    #Check for join tbale
    if join_table is not None:
        tablepath = Path(join_table)
        tablebaseName = arcpy.Describe(str(join_table)).baseName
        temptable = arcpy.management.CopyRows(join_table, str(gdb / (tablebaseName + "_temp")))

        #force GEOID to text
        arcpy.management.AddField(temptable, "GEOIDtext", "TEXT", field_length=12)
        arcpy.management.CalculateField(temptable, "GEOIDtext", expression="str(int(!GEOID!))",
                                        expression_type="PYTHON3")
        try:
            arcpy.management.JoinField(tempfc, join_field, temptable, "GEOIDtext")
        except arcpy.ExecuteError:
            print("Join failed, ensure join fields have matching names")
        with arcpy.da.SearchCursor(tempfc, [value_field]) as cursor:
            values = [row[0] for row in cursor]

            NAs = sum(1 for v in values if v is None)

            if NAs == len(values):
                print("Join failed to match, check that join fields have the same data types")
            elif NAs > 0:
                print(f"{NAs} of {len(values)} features in {value_field} are missing data")

    out_coord_sys = arcpy.SpatialReference(out_coordinate_system)
    arcpy.management.Project(tempfc, outputfc, out_coord_sys)
    arcpy.management.DeleteFeatures(tempfc)


# Problem 2 (40 points)
from pathlib import Path

def estimatePopulationInZone(source_polygons, population_field, study_zone,
                             output_fc):
    src_sr = arcpy.Describe(source_polygons).spatialReference
    zone_sr = arcpy.Describe(study_zone).spatialReference
    print(f"Source polygons have a CRS of {src_sr.name} and the study zone has a CRS of {zone_sr.name}")

    if src_sr.name != zone_sr.name:
        print("Source polygons and study zone do not have the same CRS")
        return

    gdb = Path(arcpy.Describe(source_polygons).path)
    baseName = arcpy.Describe(str(source_polygons)).baseName
    tempfc = arcpy.management.CopyFeatures(source_polygons, str(gdb / (baseName + "_temp")))

    arcpy.management.AddField(tempfc, "SRC_KM2", "DOUBLE")
    arcpy.management.CalculateGeometryAttributes(tempfc, [["SRC_KM2", "AREA"]], area_unit="SQUARE_KILOMETERS")
    print("Areas were calculated for calculated for:", arcpy.management.GetCount(source_polygons)[0])

    # Intersect source polygons with study zone, joining attributes
    arcpy.analysis.Intersect([tempfc, study_zone], output_fc, join_attributes="ALL")
    arcpy.management.AddField(output_fc, "PART_KM2", "DOUBLE")
    arcpy.management.CalculateGeometryAttributes(output_fc, [["PART_KM2", "AREA"]], area_unit="SQUARE_KILOMETERS")
    arcpy.management.AddField(output_fc, "EST_POP", "DOUBLE")

    # Use an update cursor to calculate population estimates and add them to the output. Also create a total population estimate to return
    total = 0.0
    with arcpy.da.UpdateCursor(output_fc, [population_field, "PART_KM2", "SRC_KM2", "EST_POP"]) as cursor:
        for population, part_area, src_area, _ in cursor:
            if population is not None and src_area > 0:
                cursor.updateRow([population, part_area, src_area, population * (part_area / src_area)])
                est = population * (part_area / src_area)
            else:
                cursor.updateRow([population, part_area, src_area, 0])
            total += est

    arcpy.management.Delete(tempfc)

    return total


# Problem 3 (40 points)
from pathlib import Path

def summarizeLineLength(lines, polygons, polygon_id_field, output_fc):

    #Check that both shapefiles have the same projection
    lines_sr  = arcpy.Describe(lines).spatialReference
    polygon_sr = arcpy.Describe(polygons).spatialReference

    print(f"Lines have a CRS of {lines_sr.name} and Polygons have a CRS of {polygon_sr.name}")
    if lines_sr.name != polygon_sr.name:
        print("Source polygons and study zone do not have the same CRS")
        return

    #Make temp file to add field
    gdb = Path(arcpy.Describe(lines).path)
    intersect = Path(gdb / "intersect")
    stat_table  = Path(gdb / "stats")


    arcpy.analysis.Intersect([lines, polygons], intersect, join_attributes = "ALL", output_type="LINE")

    #calculate line length
    arcpy.management.AddField(intersect, "LINE_KM", "DOUBLE")
    arcpy.management.CalculateGeometryAttributes(intersect, [["LINE_KM", "LENGTH"]], length_unit="KILOMETERS")

    #Sum line length for each polygon
    arcpy.analysis.Statistics(intersect, stat_table, [["LINE_KM", "SUM"]], polygon_id_field)

    #Join summarized line length back to the polygon feature class
    arcpy.management.JoinField(polygons, polygon_id_field, stat_table, polygon_id_field, fields = "SUM_LINE_KM")
    arcpy.management.CalculateField(polygons, "SUM_LINE_KM", expression = "0 if !SUM_LINE_KM! == None else !SUM_LINE_KM!", expression_type = "PYTHON3")


######################################################################
# MAKE NO CHANGES BEYOND THIS POINT.
######################################################################
if __name__ == "__main__" and hawkid()[1] == "hawkid":
    print("### Error: YOU MUST provide your HawkID in the hawkid() function.")
