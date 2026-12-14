###################################################################### 
# Edit the following function definition, replacing the words
# 'name' with your name and 'hawkid' with your hawkid.
# 
# Note: Your hawkid is the login name you use to access ICON, and not
# your firsname-lastname@uiowa.edu email address.
# 
# def hawkid():
#     return(["Caglar Koylu", "ckoylu"])
###################################################################### 
def hawkid():
    return(["Ben Arnold", "bwrnold"])

###################################################################### 
# Problem 1 (10 Points)
#
# This function reads all the feature classes in a workspace (folder or geodatabase) and
# prints the name of each feature class and the geometry type of that feature class in the following format:
# 'states is a point feature class'

###################################################################### 
def printFeatureClassNames(workspace):
    arcpy.env.workspace = workspace
    fcList = arcpy.ListFeatureClasses()

    #iterating through fcs, printing an f-string containing fc name and geometry type
    for fc in fcList:
        desc = arcpy.Describe(workspace + "\\" + fc)
        geom = desc.shapeType
        print(f"{fc} is a {geom} feature class.")

###################################################################### 
# Problem 2 (20 Points)
#
# This function reads all the attribute names in a feature class or shape file and
# prints the name of each attribute name and its type (e.g., integer, float, double)
# only if it is a numerical type

###################################################################### 
def printNumericalFieldNames(inputFc, workspace):
    arcpy.env.workspace = workspace
    fields = arcpy.ListFields(inputFc)

    #iterate through fields, printing an f-string with field name and field type
    for field in fields:
        if field.type in ["Integer", "Single", "Double", "SmallInteger"]:
            print(f"{field.name} has a type of {field.type}")
        else:
            pass


###################################################################### 
# Problem 3 (30 Points)
#
# Given a geodatabase with feature classes, and shape type (point, line or polygon) and an output geodatabase:
# this function creates a new geodatabase and copying only the feature classes with the given shape type into the new geodatabase

######################################################################
import os

def exportFeatureClassesByShapeType(input_geodatabase, shapeType, output_geodatabase):
    arcpy.env.workspace = input_geodatabase
    out_folder_path = os.path.dirname(output_geodatabase)
    out_name = os.path.basename(output_geodatabase)
    arcpy.management.CreateFileGDB(out_folder_path, out_name)

    #listing all feature classes
    fcList = arcpy.ListFeatureClasses()

    #iterate through fcs and pull geometry information, keeping only the fcs with the specified geometry
    for fc in fcList:
        desc = arcpy.Describe(input_geodatabase + "\\" + fc)
        geom = desc.shapeType
        if geom == shapeType:
            arcpy.management.CopyFeatures(fc, os.path.join(output_geodatabase, desc.name))
            print(f"{fc} was copied to the new output geodatabase")

###################################################################### 
# Problem 4 (40 Points)
#
# Given an input feature class or a shape file and a table in a geodatabase or a folder workspace,
# join the table to the feature class using one-to-one and export to a new feature class.
# Print the results of the joined output to show how many records matched and unmatched in the join operation. 

###################################################################### 
def exportAttributeJoin(inputFc, idFieldInputFc, inputTable, idFieldTable, workspace):
    arcpy.env.workspace = workspace
    outputName = inputFc + "Joined"

    # validate join to get the number of matches
    arcpy.management.ValidateJoin(inputFc, idFieldInputFc, inputTable, idFieldTable)
    print(arcpy.GetMessages())

    # execute join
    arcpy.management.AddJoin(inputFc, idFieldInputFc, inputTable, idFieldTable)

    # copy joined fc to make join permanent
    arcpy.management.CopyFeatures(inputFc, outputName)
   

######################################################################
# MAKE NO CHANGES BEYOND THIS POINT.
######################################################################
if __name__ == '__main__' and hawkid()[1] == "hawkid":
    print('### Error: YOU MUST provide your hawkid in the hawkid() function.')
