
#Interpolate daily PM2.5 across Minneapolis and compare it with property value.


from pathlib import Path

import arcpy
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


#Settings,

FOLDER = Path(__file__).parent
DATA_FOLDER = FOLDER / "data"                         # pull_all.py writes here
INPUT_FILE = None       # None = newest combined_daily file in data/,
                        # or e.g. "combined_daily_2026-12-16_2026-12-16.csv"
PARCELS = FOLDER / "ParcelData" / "ParcelData.gdb" / "MinneapolisResidences"  # Minneapolis single-family parcels
OUTPUT_FOLDER = FOLDER / "output"

# Parcel fields
PARCEL_ID = "PID"
MARKET_VALUE = "MKT_VAL_TO"
N_CLASSES = 5                       # market value quintiles: class 1 = lowest value

# Same bounding box as pull_all.py
WEST, SOUTH, EAST, NORTH = -93.45, 44.80, -93.08, 45.15

# Coordinate systems: sensors come in WGS 1984; everything else is in
# NAD 1983 UTM Zone 15N
WGS84 = arcpy.SpatialReference(4326)
UTM15 = arcpy.SpatialReference(26915)
CELL_SIZE = 100                     # meters

# A PurpleAir sensor is dropped for the day if it is more than this many
# median absolute deviations (MADs) away from the PurpleAir median.
OUTLIER_MADS = 3.5

# Interpolation settings
IDW_POWER = 2
NEIGHBORS = 12
SPLINE_TYPE, SPLINE_WEIGHT = "REGULARIZED", 0.1 # ArcGIS defaults
KRIGING_MODEL = "SPHERICAL"
LAG_SIZE = 2000                                 # meters, about the spacing of PurpleAir sensors

VALIDATE = True     #Validation takes a bit, so I can change this to False if I want to test something


# ARCGIS SETUP

# Create geodatabase and set workspace
arcpy.CheckOutExtension("Spatial")
arcpy.env.overwriteOutput = True
OUTPUT_FOLDER.mkdir(exist_ok=True)
GDB = OUTPUT_FOLDER / "interpolation.gdb"
if not arcpy.Exists(str(GDB)):
    arcpy.management.CreateFileGDB(str(OUTPUT_FOLDER), GDB.name)
arcpy.env.workspace = str(GDB)

# Establish the box and coordinate system
box = arcpy.Polygon(arcpy.Array([arcpy.Point(WEST, SOUTH), arcpy.Point(WEST, NORTH),
                                 arcpy.Point(EAST, NORTH), arcpy.Point(EAST, SOUTH)]), WGS84)
arcpy.env.outputCoordinateSystem = UTM15
utm_box = box.projectAs(UTM15).extent
# Round the box up to whole cells, as ArcGIS does to the rasters, so the
# parcel lookup and the maps use exactly the raster's edges.
n_columns = int(np.ceil(utm_box.width / CELL_SIZE))
n_rows = int(np.ceil(utm_box.height / CELL_SIZE))
arcpy.env.extent = arcpy.Extent(utm_box.XMin, utm_box.YMin,
                                utm_box.XMin + n_columns * CELL_SIZE, utm_box.YMin + n_rows * CELL_SIZE,
                                spatial_reference=UTM15)
arcpy.env.cellSize = CELL_SIZE


#Remove outliers, can be tricky because there could be some point-source pollution

def drop_outliers(day_data):
    purpleair = day_data[day_data["source"] == "PurpleAir"]
    median = purpleair["pm25"].median()
    mad = 1.4826 * (purpleair["pm25"] - median).abs().median()
    if mad == 0:
        return day_data
    is_outlier = (day_data["source"] == "PurpleAir") & ((day_data["pm25"] - median).abs() > OUTLIER_MADS * mad) #Checks for outlier using whatever number of MADs I put in the settings
    if is_outlier.any():
        print(f"  Dropped PurpleAir outliers: {day_data.loc[is_outlier, 'pm25'].tolist()}")
    return day_data[~is_outlier]

#XY table to point and projecting to UTM15N/26915
def make_points(table, name):
    csv_path = OUTPUT_FOLDER / f"{name}.csv"
    table.to_csv(csv_path, index=False)
    arcpy.management.XYTableToPoint(str(csv_path), name + "_wgs84", "longitude", "latitude",
                                    coordinate_system=WGS84)
    arcpy.management.Project(name + "_wgs84", name, UTM15)
    return name


# Interpolation with all 3 methods

def interpolate(points, method):
    n = int(arcpy.management.GetCount(points)[0])
    neighbors = arcpy.sa.RadiusVariable(min(NEIGHBORS, n))
    if method == "IDW":
        return arcpy.sa.Idw(points, "pm25", CELL_SIZE, IDW_POWER, neighbors)
    if method == "Spline":
        return arcpy.sa.Spline(points, "pm25", CELL_SIZE, SPLINE_TYPE, SPLINE_WEIGHT, min(NEIGHBORS, n))
    if method == "Kriging":
        model = arcpy.sa.KrigingModelOrdinary(KRIGING_MODEL, LAG_SIZE)
        return arcpy.sa.Kriging(points, "pm25", model, CELL_SIZE, neighbors)


#Needed for leave one out cross-validation
def cell_value(raster, x, y):
    value = arcpy.management.GetCellValue(raster, f"{x} {y}").getOutput(0)
    return float(value) if value not in ("NoData", "") else np.nan


#Leave one out cross-validation
def leave_one_out(points, method):
    oid = arcpy.Describe(points).OIDFieldName
    rows = list(arcpy.da.SearchCursor(points, ["OID@", "SHAPE@X", "SHAPE@Y", "pm25"]))
    errors = []
    for object_id, x, y, measured in rows:
        arcpy.analysis.Select(points, "training_points", f"{oid} <> {object_id}")
        try:
            predicted = cell_value(interpolate("training_points", method), x, y)
        except arcpy.ExecuteError:      # e.g. kriging with too few points left
            predicted = np.nan
        errors.append(predicted - measured)
    errors = np.array(errors)
    return {"n": int(np.sum(~np.isnan(errors))), "rmse": np.sqrt(np.nanmean(errors ** 2)),
            "mae": np.nanmean(np.abs(errors)), "bias": np.nanmean(errors)}


#Load in parcel data, split it into the number of classes
#I didn't dive too deep into the classification and just did quintiles for exploratory purposes

def load_parcels():
    """Parcel centroids (already UTM 15N) with market value and value class."""
    rows = arcpy.da.SearchCursor(str(PARCELS), [PARCEL_ID, MARKET_VALUE, "SHAPE@X", "SHAPE@Y"])
    parcels = pd.DataFrame(list(rows), columns=["id", "value", "x", "y"])
    zero = parcels["value"] <= 0
    print(f"Parcels: {len(parcels)}, dropped {zero.sum()} with a market value of 0")
    parcels = parcels[~zero].copy()#removes parcels with market values of $0, probably a weird artifact in the data
    parcels["value_class"] = pd.qcut(parcels["value"], N_CLASSES, labels=range(1, N_CLASSES + 1))
    # Save the dollar range of each value class for the report
    classes = parcels.groupby("value_class", observed=True)["value"].agg(["min", "max", "median", "count"])
    classes.columns = ["min_value", "max_value", "median_value", "parcels"]
    classes.to_csv(OUTPUT_FOLDER / "value_classes.csv")
    print(classes.to_string())
    return parcels

#This creates an array from the raster which makes the parcel PM 2.5 lookup faster
#This function also converts negative PM 2.5 estimates to 0. That might be bad form, but it makes more conceptual sense
def raster_to_array(raster):
    array = arcpy.RasterToNumPyArray(raster, nodata_to_value=np.nan).astype(float)
    return np.clip(array, 0, None)

#Matches the parcel centroid with a PM 2.5 value
def values_at_parcels(array, parcels):
    extent = arcpy.env.extent
    column = ((parcels["x"] - extent.XMin) // CELL_SIZE).astype(int)
    row = ((extent.YMax - parcels["y"]) // CELL_SIZE).astype(int)
    return array[row, column]


#Create maps

def save_maps(arrays, title, file_name, parcel_table, city, difference=False, sensors=None):
    if not arrays:
        return
    extent = arcpy.env.extent
    if difference:      # blue = negative, red = positive, white = no difference
        limit = max(parcel_table[name].abs().max() for name in arrays)
        colors, label = "RdBu_r", "Difference in PM2.5 (µg/m³)"
    else:
        colors, label = "YlGnBu", "PM2.5 (µg/m³)"
    columns = min(3, len(arrays))                       # at most 3 maps per row
    rows = (len(arrays) + columns - 1) // columns
    figure, axes = plt.subplots(rows, columns, figsize=(4.5 * columns, 5 * rows), squeeze=False)
    axes = axes.ravel()
    for ax in axes[len(arrays):]:
        ax.axis("off")
    for ax, (name, array) in zip(axes, arrays.items()):
        if difference:
            low, high = -limit, limit
        else:
            low, high = parcel_table[name].min(), parcel_table[name].max()
            if high - low < 0.01:                       # a flat surface
                low, high = low - 0.5, high + 0.5
        image = ax.imshow(array, cmap=colors, vmin=low, vmax=high,
                          extent=(extent.XMin, extent.XMax, extent.YMin, extent.YMax))
        if sensors and name[:2] in sensors:             # PA_... or RM_...
            xs, ys = sensors[name[:2]]
            ax.scatter(xs, ys, s=12, c="black", edgecolors="white", linewidths=0.5)
        ax.set_xlim(city[0], city[1])                   # zoom to Minneapolis
        ax.set_ylim(city[2], city[3])
        ax.set_title(name)
        ax.set_xticks([])
        ax.set_yticks([])
        if not difference:
            figure.colorbar(image, ax=ax, label=label, shrink=0.8)
    if difference:
        figure.colorbar(image, ax=list(axes), label=label, shrink=0.8)
    figure.suptitle(title)
    figure.savefig(OUTPUT_FOLDER / file_name, dpi=150)
    plt.close(figure)

#Create scatterplots
def save_scatterplots(parcel_table, columns, title, file_name):
    if not columns:
        return
    figure, axes = plt.subplots(2, 3, figsize=(12, 7), sharex=True, sharey=True)
    axes = axes.ravel()
    for ax in axes[len(columns):]:
        ax.axis("off")
    for ax, column in zip(axes, columns):
        ax.scatter(parcel_table["value"] / 1000, parcel_table[column], s=1, alpha=0.2)
        # Line of best fit: PM2.5 = a + b * log10(value), straight on the log x-axis
        ok = parcel_table[column].notna()
        x = np.log10(parcel_table.loc[ok, "value"] / 1000)
        b, a = np.polyfit(x, parcel_table.loc[ok, column], 1)
        line_x = np.linspace(x.min(), x.max(), 50)
        ax.plot(10 ** line_x, a + b * line_x, color="red", linewidth=2,
                label=f"{b:+.2f} µg/m³ per 10x value")
        ax.legend(loc="upper right", fontsize=8)
        ax.set_xscale("log")
        ax.set_title(column)
        ax.set_xlabel("Market value ($1000s)")
        ax.set_ylabel("PM2.5 (µg/m³)")
    figure.suptitle(title)
    figure.tight_layout()                               # keep titles and labels from overlapping
    figure.savefig(OUTPUT_FOLDER / file_name, dpi=150)
    plt.close(figure)


#Main

if INPUT_FILE:
    input_file = DATA_FOLDER / INPUT_FILE
else:
    input_file = max(DATA_FOLDER.glob("combined_daily_*.csv"), key=lambda f: f.stat().st_mtime)
print(f"Reading {input_file}")
sensors = pd.read_csv(input_file)
parcels = load_parcels()
# Maps zoom to the parcels (Minneapolis) plus 1 km on each side
city = (parcels["x"].min() - 1000, parcels["x"].max() + 1000,
        parcels["y"].min() - 1000, parcels["y"].max() + 1000)

for day, day_data in sensors.groupby("date"):
    print(f"\n--- {day} ---")
    tag = day.replace("-", "")
    day_data = drop_outliers(day_data)

    surfaces = {}           # e.g. surfaces["PA_IDW"] = NumPy array
    sensor_xy = {}          # sensor locations for the maps
    validation = []
    for dataset, source in [("PA", "PurpleAir"), ("RM", "AirNow")]:
        table = day_data[day_data["source"] == source]
        if len(table) < 3:
            print(f"  {source}: only {len(table)} sensors, skipped")
            continue
        points = make_points(table, f"{dataset}_points_{tag}")
        xy = [row[0] for row in arcpy.da.SearchCursor(points, ["SHAPE@XY"])]
        sensor_xy[dataset] = ([x for x, y in xy], [y for x, y in xy])
        print(f"  {source}: {len(table)} sensors")

        for method in ["IDW", "Spline", "Kriging"]:
            name = f"{dataset}_{method}"
            try:
                raster = interpolate(points, method)
            except arcpy.ExecuteError as error:          # e.g. kriging with too few monitors
                print(f"  {name}: failed, skipped ({str(error).splitlines()[0]})")
                continue
            raster.save(f"{name}_{tag}")                  # raster saved in interpolation.gdb
            surfaces[name] = raster_to_array(raster)
            print(f"  {name}: {np.nanmin(surfaces[name]):.1f} to {np.nanmax(surfaces[name]):.1f} ug/m3")
            if VALIDATE:
                validation.append({"date": day, "surface": name, **leave_one_out(points, method)})

    # Q2 and Q3: difference surfaces
    differences = {}
    for method in ["IDW", "Spline", "Kriging"]:                       # Q2
        if f"PA_{method}" in surfaces and f"RM_{method}" in surfaces:
            differences[f"PA-RM_{method}"] = surfaces[f"PA_{method}"] - surfaces[f"RM_{method}"]
    for dataset in ["PA", "RM"]:                                      # Q3
        for first, second in [("Spline", "IDW"), ("Kriging", "IDW"), ("Kriging", "Spline")]:
            if f"{dataset}_{first}" in surfaces and f"{dataset}_{second}" in surfaces:
                differences[f"{dataset}_{first}-{second}"] = (surfaces[f"{dataset}_{first}"]
                                                              - surfaces[f"{dataset}_{second}"])

    # Read every surface and difference at every parcel, then average by value class
    parcel_table = parcels[["id", "value", "value_class"]].copy()
    for name, array in {**surfaces, **differences}.items():
        parcel_table[name] = values_at_parcels(array, parcels)
    by_class = parcel_table.groupby("value_class", observed=True)[list(surfaces) + list(differences)].mean().T
    by_class.columns = [f"class_{c}" for c in by_class.columns]
    by_class["lowest_minus_highest"] = by_class["class_1"] - by_class[f"class_{N_CLASSES}"]
    by_class.insert(0, "date", day)
    print(by_class.round(2).to_string())

    # Save the tables for this day
    by_class.round(3).to_csv(OUTPUT_FOLDER / f"pm25_by_value_class_{day}.csv", index_label="surface")
    if validation:
        validation = pd.DataFrame(validation)
        validation.round(3).to_csv(OUTPUT_FOLDER / f"validation_{day}.csv", index=False)
        print(validation.round(2).to_string(index=False))

    # Maps and scatterplots
    save_maps(surfaces, f"Interpolated PM2.5 (each map has its own scale), {day}",
              f"map_surfaces_{day}.png", parcel_table, city, sensors=sensor_xy)
    save_maps({k: v for k, v in differences.items() if k.startswith("PA-RM")},
              f"Q2: PurpleAir minus regulatory, {day}", f"map_Q2_{day}.png", parcel_table, city,
              difference=True)
    save_maps({k: v for k, v in differences.items() if not k.startswith("PA-RM")},
              f"Q3: method differences, {day}", f"map_Q3_{day}.png", parcel_table, city,
              difference=True)
    save_scatterplots(parcel_table, list(surfaces), f"Q1: PM2.5 vs market value, {day}",
                      f"scatter_Q1_{day}.png")

print(f"\nDone. Results are in {OUTPUT_FOLDER}")
