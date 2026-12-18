depths = {'Creek': 1.2, 'River': 3.5, 'Pond': 0.8, 'Lake': 2.6}

print("Enter a site name:")
station = input()

if station in depths:
    print(f"The water depth at {station} is {depths[station]} meters")
else:
    print("The site was not found.")
