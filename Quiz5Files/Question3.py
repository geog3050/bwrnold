for i in myList:
    if myList.count(i) > 1:
        doop = True
        print("The list provided contains duplicate values")
        break
if doop == False:
    print("The list provided does not contain duplicate values")
        