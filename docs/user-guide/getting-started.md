# Getting started

## Draw walls

1. Click on the plan (left) to start a wall.
2. Click again to end it. The next wall starts from there.
3. Right-click or press Esc to stop drawing.

Points snap to the ends of other walls, or to a 25 cm grid. Walls that share an end join at a clean corner. Very sharp corners (under about 30°) and very short, thick walls are left with square ends that overlap. Where two walls cross, draw them as separate pieces that meet at the crossing.

## Add doors and windows

1. Choose **Door** or **Window** (keys 2 and 3; **Wall** is 1).
2. Point at a wall. The preview is red where it does not fit.
3. Click to place it.

To move one, delete it and place it again.

## Levels, floors and roofs

- **Add level** puts a new level on top and switches to it. Its **Elevation** can be changed.
- The level below shows as dashed lines, and new walls snap to its corners.
- Choose **Slab** (key 4) and click its corners one by one. Click the first corner again, or press **Enter**, to finish. **Backspace** removes the last corner; right-click or Esc cancels.
- For a rectangle, drag from one corner to the opposite one.
- The top of a slab is at its level's elevation. Its sides cannot cross or touch.
- Slab corners snap to wall corners. Click just outside a corner to reach the outer face, or on the corner itself for the centre line.
- A floor is a slab on the ground level. A roof is a slab on a level above the last walls.
- **Hide upper levels in 3D** (key H) shows only the current level and those below.
- **Delete level** works only on an empty level.

## Rooms

When walls close off a space, Maurer shows it in pale green with its floor area, measured between the faces of the walls. There is nothing to draw: move or delete a wall and the areas follow. Doors and windows do not open a room up, and a wall that sticks into a room without dividing it is not taken off the area. The status bar adds up the rooms of all levels. If a room is too small on screen to show its area, zoom in.

To name a room, choose **Room name** (key 5) and click inside it. Click a named room again to rename it, or leave the name empty to remove it. The name stays where you clicked: if a new wall divides the room, it goes with that side. If walls are removed so that two named rooms become one, the older name shows.

If the file was changed by another program or window since you opened or saved it, **Save** asks first (also when it cannot tell, for example if the file cannot be read): **Save over it**, **Save as…** to keep both, or **Cancel**.

## Location and north

Choose **Edit → Location and north…** and enter the latitude, longitude, time zone and the direction of north. South and west are negative. North is measured clockwise from the top of the plan: 0° means the top is north, 90° means north is to the right. The plan then shows a north arrow. A map service on the web gives the latitude and longitude of an address.

## Sun and shadows

Turn on **Sun and shadows** (View menu or toolbar), then pick a date and drag the time slider. The 3D view shows the ground and the shadows for that moment, and the bar says how high the sun is and in which direction. If no location is set yet, Maurer asks for it first.

- The time is the clock time of your time zone. Summer time is not applied.
- Maurer has no roof yet. To see the light inside rooms as with a closed ceiling, add a level above, draw a slab over the walls, go back to the lower level and choose **Hide upper levels in 3D**. Hidden levels still cast their shadows.
- The ground is flat, just under the lowest wall or floor slab. Neighbouring buildings and trees are not considered, and the air's bending of light near sunrise and sunset is left out.
- Nothing here is saved in the project.

## Sunlight through windows

Choose **Sunlight through windows…** (View menu, or the sun bar). Maurer works out how much direct sun comes in:

- **Windows:** for each one, the room or rooms it serves, the direction it faces, the hours with sun on it and the energy coming through, on the date chosen in the sun bar (if you have not changed it, the day Maurer was opened). Click a row to see that window in the plan.
- **Rooms through the year:** the energy entering each room on the 21st of every month. A room that gets none shows zeros. A window that runs past a partition is shared between the rooms by the width in each; the part behind a wall counts for neither, so the rooms can add up to a little less than the window.

A large project takes a while; a progress bar appears, with **Cancel**.

Walls and slabs that shade a window are taken into account. A clear sky is assumed; clouds, glass, the light of the sky and reflections are not counted, and the thickness of the wall around the window is ignored. Use the figures to compare, not to size heating or cooling. Only windows with a closed room on one side and the outdoors on the other are counted; a courtyard closed in by walls counts as a room.

## Heat estimate

Choose **Heat estimate…** (View menu, or the sun bar) to see how warm each closed room gets over a clear day, and how much heat it stores. Set the location first; Maurer asks for it if it is missing.

1. Pick the date in the sun bar before opening the window.
2. Enter the **lowest** and **highest** outdoor temperature of such a day.
3. Choose whether the **windows** are closed or open.
4. Choose the **walls** (brick, concrete or lightweight) and the **wall colour**.
5. Choose the **roof** (clay tiles with a wooden ceiling, clay tiles over a slab, or fibre-cement sheets) and the **roof colour**. A light surface takes in less sun than a dark one.

Every part of a ceiling with no room above it has this roof, whether or not you have drawn a slab there.

The table updates as you change these. Click a room to see its temperature through the day, beside the outdoor temperature; point at the curve to read a time. Your choices are kept until you close Maurer and are not saved in the project.

- **Lowest**, **Highest** and **Highest at:** the room temperature over the day.
- **Window sun:** the heat the sun brings in through the windows over the day.
- **Wall sun** and **Roof sun:** the extra heat that comes in because the sun warms the outer walls and the roof. Shade from your own building is counted.
- **Heat stored:** what the walls, roof, floor and air take up between the coolest and warmest moments.

It is a rough estimate to compare rooms and materials, not to size cooling or to predict the temperature you will measure. The same clear day repeats; all walls are taken to be of one material and colour, and so is the roof, which is taken as flat; only direct sun is counted; heat between rooms or floors, wind, clouds, people and appliances are not counted.

## Change or delete

- Right-click a wall, door, window or slab to select it (finish or cancel any wall or slab you are drawing first).
- Edit its sizes in the second toolbar, or press **Delete**. Deleting a wall also deletes its doors and windows.
- With nothing selected, the boxes set the size of the next element.
- **Undo** takes back the last change to the building. It does not reset the sizes chosen for the next element.

## Edit as text

For exact values, right-click a wall, door, window or slab, then choose **Edit → Edit as text…** (or press **F4**). You see the element as it is written in the project file:

```json
{
  "id": 2,
  "level_id": 1,
  "start": [0.0, 0.0],
  "end": [4.0, 0.0],
  "thickness": 0.15,
  "height": 2.8
}
```

Change what you need and click **Apply**. Lengths are in metres. A wall's `start` and `end` are points written as `[x, y]`. A slab's `outline` is a list of at least three such corners, like `[[0, 0], [4, 0], [4, 3]]`. A door's or window's `offset` is the distance from the wall's start to its middle, and `sill` is its height above the floor.

If something is wrong, Maurer says what, and nothing changes until you correct it. The `id` cannot be changed. One **Undo** takes back the whole change.

## Move around

- Plan: drag with the middle button to move, use the wheel to zoom.
- 3D: drag with the left button to turn, use the wheel to zoom, press **F** to frame the building.

## If the 3D view is not available

When the graphics driver is not working, for example after it crashed, Maurer shows a message in place of the 3D view. The plan keeps working and you can save. Restart the computer or update the driver, then open Maurer again.

## Save your work

Use **File → Save**. Maurer never saves over your project by itself. While you have unsaved changes it keeps a separate recovery copy, a few seconds behind your work. If Maurer closes unexpectedly, it offers to **Restore** that copy the next time it starts. If you saved the file again after that copy was made, the restored work opens as an untitled project, so your newer file is not replaced by accident. The previous save is kept next to your project with `.bak` added to its name; to go back to it, copy it and remove `.bak` from the copy's name. A project with slabs saved by Maurer 0.4 or later cannot be opened by Maurer 0.3, and neither can its `.bak`. To go back to 0.3, use the copy ending in `.v3.bak`, made the first time a 0.3 project was saved over; it does not have your later changes.
