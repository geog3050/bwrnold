Research Questions:
Q1 How does PM2.5 vary with home value? 
Q2 Does the data source change the answer? Community Monitors vs Regulatory Monitors
Q3 Does the interpolation method change the answer? IDW vs Spline vs Kriging


# pull_all.py

Purpose: Uses AirNow and PurpleAir APIs to pull regulatory sensor and community air quality sensor data for Minneapolis (or a different designated area)
Ouput:
- combined_daily_<start>_<end>.csv: A CSV that includes all air quality measuremnts for both sensor types for all days queried

Required libraries (not built in)
-  pandas
- requests
- python-dotenv

Other requirements: API keys for AirNow and PurpleAir

# interpolate_all.py

Purpose: Creates interpolated surfaces for both regulatory and PurpleAir monitors, then evaluates them answer the research questions
Outputs (for each day):
- 6 rasters (in interpolation.gdb)
- pm_25_by_value_class_<day>.csv: Mean PM 2.5 by value class
- validation_<day>.csv: leave-one-out cross validation results
- map_surfaces_<day>.png: The 6 surfaces with sensors 
- scatter_Q1_<day>.png: PM2.5 vs. market value at each parcel, with best-fit lines.
- map_Q2_<day>.png: PurpleAir minus AirNow, for each method.
- map_Q3_<day>.png: method minus method, for each dataset.


Required libraries (not built in)
- arcpy
- numpy
- pandas
- matplotlib

Other requirements: Parcel data! I don't know how many counties publish this kind of data, but for Hennepin County, MN it is available [here](https://gis-hennepin.hub.arcgis.com/maps/7975aabf6e1e42998a40a4b085ffefdf/about)
If changing parcel data, be sure to adjust the settings so that the code correctly identifies and parses the dataset. I've included a cleaned Minneapolis Parcels dataset in the uploaded folder.