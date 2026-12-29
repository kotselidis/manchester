# Manchester since 1650

A film and a drive through 370 years of the city of Manchester. The city rises from five old maps: about 1650, 1809, 1850, 1889 and about 1955. Two laser flights, in 2002 and 2020, and the open map of today bring it to our time. A narrator tells of its people and buildings, from the Romans to graphene, with the university and both football clubs. And at any moment you can go down into the streets, drive around, and look through a window into another time. Java draws all of it on your GPU with [TornadoVM](https://github.com/beehive-lab/TornadoVM).

![A street of today, with a lens into 1889](media/lens.jpg)

| | |
|---|---|
| ![Deansgate in 1850](media/1850.jpg) | ![The city of 1889](media/1889.jpg) |
| ![About 1955 becomes 2002](media/2002.jpg) | ![The city at night today](media/night.jpg) |

## Run it

You need a Mac with Apple silicon and JDK 25.

```bash
./run.sh
```

Then open http://localhost:8220.

- **Watch the film:** about thirteen minutes, with 30 chapters. Jump to any of them on the bar. The space bar pauses.
- **Drive:** W A S D or the arrow keys, Shift is faster, drag to look around. You cannot drive through houses. Click the small map to go somewhere else.
- **Fly:** drag to turn, scroll to come closer, Shift and drag to move.
- **See the real street:** near a place where an open photo was taken, the photo appears. Click it to stand where the photographer stood, and slide from our drawing to the photo. Blue dots on the small map show where photos are. For all other streets a button opens Google Street View near the same place. The demo itself has no pictures from Google.
- **Choose the year** with the slider. **Look into another time** with a split picture, or with a lens that follows the mouse.
- **Stories** has 30 places with their history, **Names** shows the buildings whose year is known, **Night** turns the lights on.

The demo ends when you close the page; `KEEP=true ./run.sh` keeps it running. `./mvnw verify` runs the tests. `./mvnw verify -Dpictures=/some/folder` also keeps the pictures that they draw.

## What is real

| | |
|---|---|
| **Mapped then** | A map of about 1650, known from a later print. The plan by R. & W. Dean of 1809. Three plans of the Ordnance Survey: surveyed 1848–50, surveyed 1888–89, and the National Grid plan of about 1955, with most sheets revised 1951–55 and a few up to 1971. Four sheets of 1889 are missing, with the cathedral and Castlefield. The plan of 1915–16 fills these gaps. The two oldest maps are bent until places that we found on both maps meet. Before that, half of the places on the plan of 1809 are less than about 7 m off, and nine of ten less than 12 m. On the map of about 1650 it is 22 m and 33 m. |
| **Outlines of the old houses** | Those of 1650 are traced by hand. The others are found by a program from their shading. It misses some, and sometimes takes a yard, a garden or a river bank for a house. |
| **Measured** | The ground, the buildings and the trees, by laser from a plane: on 7 February 2002, and in February and March 2020, one height for each square meter. Single stray heights are removed, uneven roofs are smoothed, and the holes in glass towers are filled, which makes some towers a few meters lower. The ground has the shape of 2020 at all times, also in 1650. |
| **Newer than 2020** | 245 buildings from OpenStreetMap. 164 of them have no height there, and get 9 m. |
| **Year known** | 120 of 9,979 buildings, in red from above, with years from OpenStreetMap and Wikidata. We did not check each of them. They appear in that year, in the shape that the laser measured. The tower of the cathedral, for example, was rebuilt in the 1860s. The Old Wellington Inn appears in 1999, when it was moved to its place. |
| **Painted in 1852** | "Manchester from Kersal Moor" by William Wyld. Where he stood, how high, and how wide he saw are estimates. They put the cathedral on his church tower and the spire of St John's in Salford on one of his spires. Two places can always be made to fit, so this is no proof. His cathedral is about three times as large as it would look from there. |
| **Our drawing** | Everything on the walls and on the ground: walls, windows, doors, shops, cobbles, pavements, road lines, lamps and weather. The walls are 24 pictures from an image network, in the styles of Manchester's houses: timber, cottages, mills, warehouses, offices, flats and glass. A house gets one of them that fits its time, height and use, and its material if OpenStreetMap knows it. So a wall does not show how that house really looks, except for the buildings below. Street names in the past are those of today. |
| **Rebuilt from photos** | The walls of ten buildings: Town Hall, Town Hall Extension, Central Library, Midland Hotel, Free Trade Hall, Royal Exchange, Corn Exchange, Asia House, Cathedral and Watts Warehouse. An image network made a straight front from an open photo of each. It filled in what the photo does not show, and it makes mistakes, so windows and ornaments are not exact. All sides of a building get the same front. The shape and the height are measured. |
| **A guess** | The heights of the old houses, about 4 to 16 m. Only blocks with the same outline in 2002 have a measured height: 19 of the 459 hectares of houses of 1889, and 31 of the 391 of about 1955. When a house came or went between two maps: new ones rise and old ones sink bit by bit, and the city of 2002 spreads from the cathedral. |
| **The stories** | Written in our own words, mostly from the Wikipedia articles that each stop links to, which can have mistakes. |

We found no aerial or satellite photo of the city centre with an open license that is sharp enough for the streets. The narrator is a synthetic voice: [Kokoro](https://huggingface.co/hexgrad/Kokoro-82M), made in Java with [jinfer](https://github.com/qxoticai/qxotic).

## Data

The programs in `tools` make the files in `src/main/resources/data` from:

- Heights: Environment Agency, LIDAR Composite [DTM](https://environment.data.gov.uk/dataset/13787b9a-26a4-4775-8523-806d13af58fc) and [last return DSM](https://environment.data.gov.uk/dataset/9ba4d5ac-d596-445a-9056-dae3ddec0178), and the yearly LIDAR surveys of 2002, 2013 and 2015, © Environment Agency copyright and/or database right 2022, [Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/)
- Plans of 1848–50 (1:1,056), 1888–89 (1:500), 1915–16 (1:2,500) and about 1955 (1:1,250): Ordnance Survey, reproduced with the permission of the [National Library of Scotland](https://maps.nls.uk/), [CC BY](https://creativecommons.org/licenses/by/4.0/), changed. The library asks for a fee when its map tile service is used [commercially](https://maps.nls.uk/guides/georeferencing/commercial-use/). The demo itself does not call that service, only the programs in `tools` do.
- [Plan of 1809](https://commons.wikimedia.org/wiki/File:A_Plan_of_Manchester_and_Salford,_published_by_Rand_W._Dean_1809_-_btv1b8443186z.jpg): Bibliothèque nationale de France, public domain
- [Map of about 1650](https://commons.wikimedia.org/wiki/File:Map_of_manchester_circa_1650.jpg): public domain
- [Painting](https://commons.wikimedia.org/wiki/File:Wyld,_William_-_Manchester_from_Kersal_Moor,_with_rustic_figures_and_goats_-_Google_Art_Project.jpg): William Wyld, 1852, public domain
- Outlines of today's buildings, streets, trees, water and parks: © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), [ODbL](https://opendatacommons.org/licenses/odbl/1-0/)
- Street photos: [Panoramax](https://panoramax.xyz) and [Geograph](https://www.geograph.org.uk) through Wikimedia Commons, CC BY-SA. Each photo shows its author, year, license and a link; all are listed in `src/main/resources/META-INF/resources/photos/photos.json`
- Pictures of walls: made with [FLUX.2 klein 4B](https://huggingface.co/black-forest-labs/FLUX.2-klein-4B) in Java with [jitNN](https://github.com/beestream-ai/jitNN)
- Photos behind the ten rebuilt walls, changed: [Town Hall](https://commons.wikimedia.org/wiki/File:Council_Building.jpg) by Bobby farrimond, [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0); [Town Hall Extension](https://commons.wikimedia.org/wiki/File:Manchester_Town_Hall_Extension_%281%29.jpg) by Rept0n1x, [CC BY-SA 2.0](https://creativecommons.org/licenses/by-sa/2.0); [Central Library](https://commons.wikimedia.org/wiki/File:Manchester_Central_Library_%28120894971%29.jpg) by Juniorekf, [CC BY 3.0](https://creativecommons.org/licenses/by/3.0); [Midland Hotel](https://commons.wikimedia.org/wiki/File:Manchester_Midland_Hotel_2467.JPG) by Clem Rutter, Rochester, Kent, [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0); [Free Trade Hall](https://commons.wikimedia.org/wiki/File:Free_Trade_Hall_1.JPG) by KJP1, [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0); [Royal Exchange](https://commons.wikimedia.org/wiki/File:At_Manchester_2009_102.jpg) by Mike Peel (www.mikepeel.net), [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0); [Corn Exchange](https://commons.wikimedia.org/wiki/File:Corn_exchange_far_loz.JPG) by Alex Lozupone, [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0); [Asia House](https://commons.wikimedia.org/wiki/File:Asia_House_3.JPG) by KJP1, [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0); [Cathedral](https://commons.wikimedia.org/wiki/File:2018_Manchester_Cathedral_%285%29.jpg) by Chris06, [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0); [Watts Warehouse (Britannia Hotel)](https://commons.wikimedia.org/wiki/File:Britannia_Hotel_Manchester.jpg) by Cnbrb at English Wikipedia, [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/). The walls made from CC BY-SA photos have the same license as their photo.
- Years of buildings: OpenStreetMap and [Wikidata](https://www.wikidata.org), CC0
- Colors of the land around: contains modified Copernicus Sentinel data 2020

To make the files again, install `rasterio pyproj numpy scipy pillow shapely` in a Python environment and run these one after the other. The folder keeps the downloads.

```bash
for t in prepare streets century rides around houses photos; do python tools/$t.py some/folder; done
```

The pictures of walls come from `tools/Facade.java`, with the words in `tools/walls.txt`, and `tools/walls.py` cuts them. The first lines of `tools/speak.py` tell how to record the narrator again after a change of a text.
