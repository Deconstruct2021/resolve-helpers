# Examples

These files are synthetic. Nothing in this folder comes from a real project.

`sequences/plate/` is three 1x1 PNG files, `plate_0001.png` through `plate_0003.png`, plus `plate.txt`. The text is the Comments sidecar.

`sequences/grade/` is three empty `.jpg` files, `grade.1001.jpg` through `grade.1003.jpg`, plus `grade.json`. The JSON file is text for the Description field. It is not parsed. The JPEG files have no image data. `import-sequences` groups files by name and does not open the pixels. Resolve itself will reject an empty file when it tries to decode a frame.

`sequences/wedges/` holds two sequences, so the bin name comes from the prefix rather than the folder. `wedge_001.tif` through `wedge_003.tif` are 1x1 uncompressed RGB TIFF files. `other_001.exr` through `other_003.exr` are empty. They are not valid OpenEXR images.

`markers.csv` is the marker export shape. The timecodes were calculated for a 24 fps timeline whose start timecode is `01:00:00:00`. Import uses the `frame` column when it is filled.

`render-jobs.csv` is the render-job shape. `output` and `output/second` are relative folder names, not real directories. A render on your machine needs a preset that already exists and a folder Resolve can write to.
