sites = [['Creek', 1.2], ['River', 3.5], ['Pond', 0.8], ['Lake', 2.6]]
meter2 = []
x = 0

for i in sites:
    if sites[x][1] > 2:
        meter2.append(sites[x][0])
    x+=1
    
print(f"The following sites are deeper than 2 meters: {meter2}")