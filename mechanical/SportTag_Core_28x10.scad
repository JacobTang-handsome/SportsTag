// SportTag size gauge. Units are mm. For static fit checks.
diameter = 28;
height = 10;
chamfer = 0.8;
$fn = 96;

radius = diameter / 2;
assert(chamfer > 0 && 2 * chamfer < min(height, diameter));
rotate_extrude()
    polygon([[0, 0], [radius - chamfer, 0], [radius, chamfer],
             [radius, height - chamfer], [radius - chamfer, height], [0, height]]);
