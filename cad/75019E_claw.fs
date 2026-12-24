FeatureScript 3149;
import(path : "onshape/std/common.fs", version : "3149.0");

// 75019E claw: floating roller intake, modelled from seven photos.
// Axes: X = left/right, Y = along the shafts (+Y is the motor side), Z = up out of the motor-on-top photo.
// All sizes are inches and are estimates read from the photos.

export const ARM_ANGLE_BOUNDS = { (degree) : [-30, 0, 30] } as AngleBoundSpec;

const CENTER_X = 0.75;    // half the 36T gear centre distance
const WHEEL_X = 4.75;     // wheel shaft
const POST_X = 2.25;      // frame posts
const CHAIN_Y = 1.6;
const SPR_R = 0.385;      // 6T high strength sprocket pitch radius

annotation { "Feature Type Name" : "Claw75019E" }
export const claw75019E = defineFeature(function(context is Context, id is Id, definition is map)
    precondition
    {
        annotation { "Name" : "Arm swing angle" }
        isAngle(definition.armAngle, ARM_ANGLE_BOUNDS);
    }
    {
        const st = new box({ "n" : 0, "bodies" : [], "sketches" : [] });
        buildFrame(context, id, st);
        buildCenterDrive(context, id, st);
        buildMotor(context, id, st);
        for (var s in [-1, 1])
        {
            const mark = size(st[].bodies);
            buildArm(context, id, st, s);
            buildWheelShaft(context, id, st, s);
            buildChain(context, id, st, s);
            if (abs(definition.armAngle) > 0.001 * degree)
            {
                const moved = subArray(st[].bodies, mark, size(st[].bodies));
                const axisLine = line(vector(s * CENTER_X, 0, 0) * inch, vector(0, 1, 0));
                opTransform(context, nextId(id, st), {
                            "bodies" : qUnion(moved),
                            "transform" : rotationAround(axisLine, -s * definition.armAngle) });
            }
        }
        buildBandsAndTies(context, id, st);
        opDeleteBodies(context, nextId(id, st), { "entities" : qUnion(st[].sketches) });
    }, { armAngle : 0 * degree });

// ---------- helpers ----------

function nextId(id is Id, st is box) returns Id
{
    st[].n += 1;
    return id + ("p" ~ st[].n);
}

function pt(x, y, z) returns Vector
{
    return vector(x, y, z) * inch;
}

function paint(context is Context, q is Query, rgb is array, name is string)
{
    setProperty(context, { "entities" : q, "propertyType" : PropertyType.APPEARANCE,
                "value" : color(rgb[0], rgb[1], rgb[2]) });
    setProperty(context, { "entities" : q, "propertyType" : PropertyType.NAME, "value" : name });
}

const ALU = [0.76, 0.77, 0.79];
const STEEL = [0.55, 0.57, 0.6];
const BLACK = [0.08, 0.08, 0.09];
const DARK = [0.2, 0.2, 0.21];
const RED = [0.82, 0.1, 0.1];
const GREEN = [0.05, 0.45, 0.25];
const GREY = [0.68, 0.69, 0.7];
const TAN = [0.83, 0.72, 0.55];
const ORANGE = [1, 0.45, 0.05];
const PINK = [0.93, 0.35, 0.6];

function keep(context is Context, st is box, bodyId is Id, rgb is array, name is string) returns Query
{
    const q = qBodyType(qCreatedBy(bodyId, EntityType.BODY), BodyType.SOLID);
    paint(context, q, rgb, name);
    st[].bodies = append(st[].bodies, q);
    return q;
}

function block(context is Context, id is Id, st is box, a is array, b is array, rgb is array, name is string) returns Query
{
    const pid = nextId(id, st);
    fCuboid(context, pid, { "corner1" : pt(a[0], a[1], a[2]), "corner2" : pt(b[0], b[1], b[2]) });
    return keep(context, st, pid, rgb, name);
}

function cyl(context is Context, id is Id, st is box, a is array, b is array, r, rgb is array, name is string) returns Query
{
    const pid = nextId(id, st);
    fCylinder(context, pid, { "bottomCenter" : pt(a[0], a[1], a[2]), "topCenter" : pt(b[0], b[1], b[2]),
                "radius" : r * inch });
    return keep(context, st, pid, rgb, name);
}

// Extrude a closed polygon along "x", "y" or "z". Points are (Y,Z), (X,Z) or (X,Y) in inches.
function prism(context is Context, id is Id, st is box, axis is string, at, pts is array, depth, rgb is array, name is string) returns Query
{
    var origin = pt(0, 0, at);
    var normal = vector(0, 0, 1);
    var xDir = vector(1, 0, 0);
    var dir = vector(0, 0, 1);
    if (axis == "x")
    {
        origin = pt(at, 0, 0);
        normal = vector(1, 0, 0);
        xDir = vector(0, 1, 0);
        dir = vector(1, 0, 0);
    }
    if (axis == "y")
    {
        origin = pt(0, at, 0);
        normal = vector(0, -1, 0);
        dir = vector(0, 1, 0);
    }
    const sid = nextId(id, st);
    const sk = newSketchOnPlane(context, sid, { "sketchPlane" : plane(origin, normal, xDir) });
    var points = [];
    for (var p in pts)
    {
        points = append(points, vector(p[0], p[1]) * inch);
    }
    points = append(points, points[0]);
    skPolyline(sk, "poly", { "points" : points });
    skSolve(sk);
    const eid = nextId(id, st);
    opExtrude(context, eid, { "entities" : qSketchRegion(sid), "direction" : dir,
                "endBound" : BoundingType.BLIND, "endDepth" : depth * inch });
    st[].sketches = append(st[].sketches, qCreatedBy(sid, EntityType.BODY));
    return keep(context, st, eid, rgb, name);
}

function cut(context is Context, id is Id, st is box, targets is Query, tools is array)
{
    const toolQ = qUnion(tools);
    opBoolean(context, nextId(id, st), { "tools" : toolQ, "targets" : targets,
                "operationType" : BooleanOperationType.SUBTRACTION });
}

function ngon(cu, cv, r, n is number, phase) returns array
{
    var out = [];
    for (var i = 0; i < n; i += 1)
    {
        const a = phase + i * 360 * degree / n;
        out = append(out, [cu + r * cos(a), cv + r * sin(a)]);
    }
    return out;
}

// Square shaft, 1/8 in, along Y
function shaft(context is Context, id is Id, st is box, x, z, y0, y1)
{
    block(context, id, st, [x - 0.0625, y0, z - 0.0625], [x + 0.0625, y1, z + 0.0625], STEEL, "Shaft");
}

function collar(context is Context, id is Id, st is box, x, z, y0)
{
    const c = cyl(context, id, st, [x, y0, z], [x, y0 + 0.25, z], 0.22, STEEL, "Shaft collar");
    const bore = block(context, id, st, [x - 0.064, y0 - 0.05, z - 0.064], [x + 0.064, y0 + 0.3, z + 0.064], STEEL, "tool");
    const setScrew = cyl(context, id, st, [x, y0 + 0.125, z + 0.1], [x, y0 + 0.125, z + 0.3], 0.07, STEEL, "tool");
    cut(context, id, st, c, [bore, setScrew]);
}

function spacer(context is Context, id is Id, st is box, x, z, y0, y1)
{
    const c = cyl(context, id, st, [x, y0, z], [x, y1, z], 0.15, BLACK, "Spacer");
    const bore = block(context, id, st, [x - 0.064, y0 - 0.05, z - 0.064], [x + 0.064, y1 + 0.05, z + 0.064], BLACK, "tool");
    cut(context, id, st, c, [bore]);
}

// Nylock nut and screw head, axis Y or Z. dir = +1 or -1 (the way the part faces).
function nylock(context is Context, id is Id, st is box, axis is string, x, y, z, dir)
{
    if (axis == "z")
    {
        prism(context, id, st, "z", dir > 0 ? z : z - 0.16, ngon(x, y, 0.19, 6, 0 * degree), 0.16, STEEL, "Nylock nut");
        cyl(context, id, st, [x, y, z + dir * 0.16], [x, y, z + dir * 0.23], 0.14, STEEL, "Nylock collar");
        cyl(context, id, st, [x, y, z + dir * 0.23], [x, y, z + dir * 0.3], 0.082, DARK, "Screw end");
    }
    else
    {
        prism(context, id, st, "y", dir > 0 ? y : y - 0.16, ngon(x, z, 0.19, 6, 0 * degree), 0.16, STEEL, "Nylock nut");
        cyl(context, id, st, [x, y + dir * 0.16, z], [x, y + dir * 0.23, z], 0.14, STEEL, "Nylock collar");
        cyl(context, id, st, [x, y + dir * 0.23, z], [x, y + dir * 0.3, z], 0.082, DARK, "Screw end");
    }
}

function torx(context is Context, id is Id, st is box, x, y, z, dir)
{
    const head = cyl(context, id, st, [x, y, z], [x, y, z + dir * 0.1], 0.18, STEEL, "Button head screw");
    const star = prism(context, id, st, "z", dir > 0 ? z + 0.04 : z - 0.14, ngon(x, y, 0.08, 6, 30 * degree), 0.1, DARK, "tool");
    cut(context, id, st, head, [star]);
}

// Black VEX bearing flat lying in the X-Z plane, long side along X
function bearingFlat(context is Context, id is Id, st is box, x, y0, y1, z)
{
    const body = block(context, id, st, [x - 0.68, y0, z - 0.19], [x + 0.68, y1, z + 0.19], BLACK, "Bearing flat");
    var tools = [];
    for (var dx in [-0.5, 0, 0.5])
    {
        tools = append(tools, cyl(context, id, st, [x + dx, y0 - 0.05, z], [x + dx, y1 + 0.05, z], 0.09, BLACK, "tool"));
    }
    for (var dx in [-0.25, 0.25])
    {
        tools = append(tools, block(context, id, st, [x + dx - 0.07, y0 - 0.05, z + 0.08], [x + dx + 0.07, y1 + 0.05, z + 0.25], BLACK, "tool"));
    }
    cut(context, id, st, body, tools);
}

// ---------- frame ----------

function buildFrame(context is Context, id is Id, st is box)
{
    // Two cross channels: web at yWeb, flanges running away from the centre
    for (var rail in [[1.95, 1, "Front rail (motor side)"], [-1.25, -1, "Rear rail"]])
    {
        const yw = rail[0];
        const d = rail[1];
        const web = block(context, id, st, [-2.55, yw, -0.79], [2.55, yw + d * 0.046, 0.55], ALU, rail[2]);
        var webHoles = [];
        for (var i = -4; i <= 4; i += 1)
        {
            for (var z in [-0.45, 0, 0.3])
            {
                const x = i * 0.5;
                webHoles = append(webHoles, block(context, id, st, [x - 0.09, yw - 0.1, z - 0.09], [x + 0.09, yw + 0.1, z + 0.09], ALU, "tool"));
            }
        }
        cut(context, id, st, web, webHoles);
        for (var z in [-0.79, 0.504])
        {
            const fl = block(context, id, st, [-2.55, yw, z], [2.55, yw + d * 0.5, z + 0.046], ALU, rail[2]);
            var holes = [];
            for (var i = -4; i <= 4; i += 1)
            {
                const x = i * 0.5;
                const yc = yw + d * 0.25;
                holes = append(holes, block(context, id, st, [x - 0.09, yc - 0.09, z - 0.05], [x + 0.09, yc + 0.09, z + 0.1], ALU, "tool"));
            }
            const notch = prism(context, id, st, "z", z - 0.05,
                [[-0.1, yw + d * 0.55], [0.1, yw + d * 0.55], [0, yw + d * 0.4]], 0.15, ALU, "tool");
            cut(context, id, st, fl, append(holes, notch));
        }
    }
    // Lower cross bar held by two nylocks at the ends
    const bar = block(context, id, st, [-2.95, -2.2, 0.55], [2.95, -1.55, 0.61], ALU, "Rear cross bar");
    var barHoles = [];
    for (var x in [-2.25, -1.75, -1.25, -0.75, 0.75, 1.25, 1.75, 2.25])
    {
        barHoles = append(barHoles, block(context, id, st, [x - 0.09, -1.97, 0.5], [x + 0.09, -1.79, 0.7], ALU, "tool"));
    }
    cut(context, id, st, bar, barHoles);
    for (var x in [-2.72, 2.72])
    {
        nylock(context, id, st, "z", x, -1.875, 0.61, 1);
    }
    // Two-wide mounting tab with notched sides
    const tab = prism(context, id, st, "z", 0.61,
        [[-0.5, -1.65], [0.5, -1.65], [0.5, -2.4], [0.43, -2.47], [0.5, -2.54], [0.5, -3.4], [0.43, -3.47],
         [0.5, -3.54], [0.5, -3.83], [0.4, -3.93], [0.08, -3.93], [0, -3.85], [-0.08, -3.93], [-0.4, -3.93],
         [-0.5, -3.83], [-0.5, -3.54], [-0.43, -3.47], [-0.5, -3.4], [-0.5, -2.54], [-0.43, -2.47], [-0.5, -2.4]],
        0.06, ALU, "Mounting tab");
    var tabHoles = [];
    for (var y in [-2.2, -2.7, -3.2, -3.7])
    {
        for (var x in [-0.25, 0.25])
        {
            tabHoles = append(tabHoles, block(context, id, st, [x - 0.09, y - 0.09, 0.55], [x + 0.09, y + 0.09, 0.75], ALU, "tool"));
        }
        tabHoles = append(tabHoles, cyl(context, id, st, [0, y + 0.25, 0.55], [0, y + 0.25, 0.75], 0.09, ALU, "tool"));
    }
    cut(context, id, st, tab, tabHoles);
    torx(context, id, st, -0.27, -1.87, 0.67, 1);
    torx(context, id, st, 0.27, -1.87, 0.67, 1);

    // Square posts, post shafts with collars, stop standoffs, outer standoffs
    for (var s in [-1, 1])
    {
        const x = s * POST_X;
        block(context, id, st, [x - 0.125, -1.204, -0.87], [x + 0.125, 1.95, -0.62], ALU, "Frame standoff");
        torx(context, id, st, x, 2.2, -0.79, -1);
        torx(context, id, st, x, -1.5, -0.79, -1);
        shaft(context, id, st, x, 0.45, -1.6, 2.25);
        spacer(context, id, st, x, 0.45, -0.5, -0.02);
        spacer(context, id, st, x, 0.45, 0.02, 0.5);
        collar(context, id, st, x, 0.45, -1.2);
        collar(context, id, st, x, 0.45, -0.92);
        collar(context, id, st, x, 0.45, 0.55);
        const inner = x - s * 0.2;
        const tip = x - s * 0.75;
        prism(context, id, st, "x", min(inner, tip), ngon(-0.8, 0.45, 0.17, 6, 0 * degree), abs(tip - inner), ALU, "Stop standoff");
        cyl(context, id, st, [tip, -0.8, 0.45], [tip - s * 0.1, -0.8, 0.45], 0.18, STEEL, "Stop screw");
        prism(context, id, st, "x", s > 0 ? 2.55 : -3.55, ngon(2.2, 0.3, 0.1, 6, 0 * degree), 1.0, ALU, "Side standoff");
    }
}

// ---------- gears, centre shafts, motor ----------

function spurGear(context is Context, id is Id, st is box, cx, y0, width, teeth is number, phase, name is string) returns Query
{
    const pitchR = teeth / 48;
    const outer = pitchR + 1 / 24;
    const rootR = pitchR - 0.052;
    var pts = [];
    for (var i = 0; i < teeth; i += 1)
    {
        const a = phase + i * 360 * degree / teeth;
        const step = 360 * degree / teeth;
        for (var c in [[-0.34, rootR], [-0.17, outer], [0.17, outer], [0.34, rootR]])
        {
            pts = append(pts, [cx + c[1] * cos(a + c[0] * step), c[1] * sin(a + c[0] * step)]);
        }
    }
    return prism(context, id, st, "y", y0, pts, width, RED, name);
}

function faceRecess(context is Context, id is Id, st is box, gearQ is Query, cx, yFace, depth)
{
    const ring = cyl(context, id, st, [cx, yFace - depth, 0], [cx, yFace + depth, 0], 0.62, RED, "tool");
    const hubCore = cyl(context, id, st, [cx, yFace - depth - 0.05, 0], [cx, yFace + depth + 0.05, 0], 0.25, RED, "tool");
    cut(context, id, st, ring, [hubCore]);
    cut(context, id, st, gearQ, [ring]);
}

function buildCenterDrive(context is Context, id is Id, st is box)
{
    for (var s in [-1, 1])
    {
        const x = s * CENTER_X;
        const phase = s < 0 ? 0 * degree : 5 * degree;

        const thick = spurGear(context, id, st, x, 0.55, 0.5, 36, phase, "36T high strength gear");
        faceRecess(context, id, st, thick, x, 1.05, 0.15);
        const b1 = block(context, id, st, [x - 0.064, 0.4, -0.064], [x + 0.064, 1.2, 0.064], RED, "tool");
        cut(context, id, st, thick, [b1]);

        const thin = spurGear(context, id, st, x, -0.92, 0.25, 36, phase, "36T gear");
        faceRecess(context, id, st, thin, x, -0.92, 0.07);
        const b2 = block(context, id, st, [x - 0.064, -1.0, -0.064], [x + 0.064, -0.6, 0.064], RED, "tool");
        cut(context, id, st, thin, [b2]);
        cyl(context, id, st, [x, -0.67, 0], [x, -0.55, 0], 0.17, RED, "Gear boss");

        collar(context, id, st, x, 0, -1.2);
        bearingFlat(context, id, st, s * 0.72, -1.43, -1.25, 0);
        collar(context, id, st, x, 0, -1.69);
        for (var dx in [-0.5, 0.5])
        {
            nylock(context, id, st, "y", s * 0.72 + dx, -1.43, 0, -1);
        }
    }
    shaft(context, id, st, -CENTER_X, 0, -2.3, 2.35);
    shaft(context, id, st, CENTER_X, 0, -3.1, 2.75);
}

function buildMotor(context is Context, id is Id, st is box)
{
    const body = block(context, id, st, [-0.6, 2.75, -0.75], [1.5, 4.6, 0.65], BLACK, "V5 Smart Motor");
    var slots = [];
    for (var i = 0; i < 9; i += 1)
    {
        const x = -0.45 + i * 0.12;
        slots = append(slots, block(context, id, st, [x, 3.3, 0.55], [x + 0.055, 4.15, 0.75], BLACK, "tool"));
    }
    slots = append(slots, block(context, id, st, [-0.7, 3.0, 0.6], [1.6, 3.04, 0.75], BLACK, "tool"));
    cut(context, id, st, body, slots);
    block(context, id, st, [0.05, 2.45, -0.3], [0.42, 2.75, 0.3], BLACK, "Motor mount neck");
    block(context, id, st, [0.55, 2.45, -0.3], [0.95, 2.75, 0.3], BLACK, "Motor mount neck");
}

// ---------- arms, wheels, chain ----------

function buildArm(context is Context, id is Id, st is box, s)
{
    const inner = s * 0.35;
    const outer = s * 5.0;
    const lo = min(inner, outer);
    const hi = max(inner, outer);
    const name = s < 0 ? "Left arm channel" : "Right arm channel";

    const web = block(context, id, st, [lo, -0.5, -0.3], [hi, 0.5, -0.254], ALU, name);
    var holes = [];
    for (var i = 0; i < 18; i += 1)
    {
        const x = s * (0.55 + i * 0.25);
        for (var y in (i % 2 == 0 ? [-0.25, 0.25] : [0]))
        {
            holes = append(holes, block(context, id, st, [x - 0.085, y - 0.085, -0.4], [x + 0.085, y + 0.085, -0.2], ALU, "tool"));
        }
    }
    for (var side in [-1, 1])
    {
        holes = append(holes, prism(context, id, st, "z", -0.4,
                [[s * 3.9 - 0.1, side * 0.55], [s * 3.9 + 0.1, side * 0.55], [s * 3.9, side * 0.4]], 0.2, ALU, "tool"));
    }
    cut(context, id, st, web, holes);

    for (var y0 in [-0.5, 0.454])
    {
        const fl = block(context, id, st, [lo, y0, -0.254], [hi, y0 + 0.046, 0.25], ALU, name);
        var fh = [];
        for (var k = 0; k <= 8; k += 1)
        {
            const x = s * (CENTER_X + k * 0.5);
            fh = append(fh, cyl(context, id, st, [x, y0 - 0.05, 0], [x, y0 + 0.1, 0], 0.1, ALU, "tool"));
        }
        fh = append(fh, cyl(context, id, st, [s * POST_X, y0 - 0.05, 0.2], [s * POST_X, y0 + 0.1, 0.2], 0.06, ALU, "tool"));
        cut(context, id, st, fl, fh);
    }
    // bearing flats inside both ends of the channel, with their nuts
    for (var cx in [s * CENTER_X + s * 0.3, s * WHEEL_X - s * 0.45])
    {
        bearingFlat(context, id, st, cx, -0.454, -0.27, 0);
        bearingFlat(context, id, st, cx, 0.27, 0.454, 0);
        nylock(context, id, st, "y", cx - s * 0.1, -0.27, 0.02, 1);
        nylock(context, id, st, "y", cx + s * 0.35, -0.27, -0.02, 1);
    }
}

function flexWheel(context is Context, id is Id, st is box, x, y)
{
    const tyre = cyl(context, id, st, [x, y - 0.25, 0], [x, y + 0.25, 0], 1.0, GREY, "2in flex wheel");
    var windows = [];
    for (var i = 0; i < 6; i += 1)
    {
        const a = i * 60 * degree;
        var pts = [];
        for (var c in [[0.4, -19], [0.77, -24], [0.79, 0], [0.77, 24], [0.4, 19]])
        {
            pts = append(pts, [x + c[0] * cos(a + c[1] * degree), c[0] * sin(a + c[1] * degree)]);
        }
        windows = append(windows, prism(context, id, st, "y", y - 0.3, pts, 0.6, GREY, "tool"));
    }
    windows = append(windows, cyl(context, id, st, [x, y - 0.3, 0], [x, y + 0.3, 0], 0.26, GREY, "tool"));
    cut(context, id, st, tyre, windows);
    const hub = cyl(context, id, st, [x, y - 0.29, 0], [x, y + 0.29, 0], 0.26, BLACK, "Wheel insert");
    const bore = block(context, id, st, [x - 0.064, y - 0.35, -0.064], [x + 0.064, y + 0.35, 0.064], BLACK, "tool");
    cut(context, id, st, hub, [bore]);
}

function buildWheelShaft(context is Context, id is Id, st is box, s)
{
    const x = s * WHEEL_X;
    const top = s < 0 ? 4.45 : 3.85;
    shaft(context, id, st, x, 0, -3.45, top);
    for (var y in [2.4, 0.9, -1.45, -2.45])
    {
        flexWheel(context, id, st, x, y);
    }
    const g = spurGear(context, id, st, x, 2.7, 0.25, 36, 0 * degree, "36T gear on wheel shaft");
    faceRecess(context, id, st, g, x, 2.95, 0.07);
    const gb = block(context, id, st, [x - 0.064, 2.6, -0.064], [x + 0.064, 3.05, 0.064], RED, "tool");
    cut(context, id, st, g, [gb]);
    collar(context, id, st, x, 0, 2.95);
    collar(context, id, st, x, 0, -3.0);
    spacer(context, id, st, x, 0, 1.18, 1.38);
    spacer(context, id, st, x, 0, 1.82, 2.11);
    spacer(context, id, st, x, 0, 0.5, 0.61);
    spacer(context, id, st, x, 0, -0.84, -0.5);
    spacer(context, id, st, x, 0, -1.16, -0.86);
    spacer(context, id, st, x, 0, -2.16, -1.74);
}

function sprocket(context is Context, id is Id, st is box, cx, rgb is array, name is string)
{
    var pts = [];
    for (var i = 0; i < 6; i += 1)
    {
        const a = i * 60 * degree + 30 * degree;
        for (var c in [[-26, 0.26], [-11, 0.43], [11, 0.43], [26, 0.26]])
        {
            pts = append(pts, [cx + c[1] * cos(a + c[0] * degree), c[1] * sin(a + c[0] * degree)]);
        }
    }
    const sp = prism(context, id, st, "y", CHAIN_Y - 0.1, pts, 0.2, rgb, name);
    const bore = block(context, id, st, [cx - 0.064, CHAIN_Y - 0.2, -0.064], [cx + 0.064, CHAIN_Y + 0.2, 0.064], rgb, "tool");
    cut(context, id, st, sp, [bore]);
}

// Position (x, z) at distance d around the chain loop between two sprockets
function chainPoint(d, x0, x1) returns array
{
    const straight = x1 - x0;
    const arc = PI * SPR_R;
    const total = 2 * straight + 2 * arc;
    var t = d - floor(d / total) * total;
    if (t < straight)
        return [x0 + t, SPR_R];
    t -= straight;
    if (t < arc)
    {
        const a = (90 - t / arc * 180) * degree;
        return [x1 + SPR_R * cos(a), SPR_R * sin(a)];
    }
    t -= arc;
    if (t < straight)
        return [x1 - t, -SPR_R];
    t -= straight;
    const b = (270 - t / arc * 180) * degree;
    return [x0 + SPR_R * cos(b), SPR_R * sin(b)];
}

function buildChain(context is Context, id is Id, st is box, s)
{
    const x0 = min(s * CENTER_X, s * WHEEL_X);
    const x1 = max(s * CENTER_X, s * WHEEL_X);
    sprocket(context, id, st, s * CENTER_X, GREEN, "6T sprocket (drive)");
    sprocket(context, id, st, s * WHEEL_X, RED, "6T sprocket (wheel)");

    const total = 2 * (x1 - x0) + 2 * PI * SPR_R;
    const links = round(total / 0.385);
    const p = total / links;
    for (var i = 0; i < links; i += 1)
    {
        const a = chainPoint(i * p, x0, x1);
        const b = chainPoint((i + 1) * p, x0, x1);
        cyl(context, id, st, [a[0], CHAIN_Y - 0.2, a[1]], [a[0], CHAIN_Y + 0.2, a[1]], 0.095, DARK, "Chain roller");
        const len = sqrt((b[0] - a[0]) ^ 2 + (b[1] - a[1]) ^ 2);
        const nx = -(b[1] - a[1]) / len * 0.085;
        const nz = (b[0] - a[0]) / len * 0.085;
        const off = i % 2 == 0 ? 0.2 : 0.13;
        for (var side in [-1, 1])
        {
            prism(context, id, st, "y", CHAIN_Y + side * off - 0.025,
                [[a[0] + nx, a[1] + nz], [b[0] + nx, b[1] + nz], [b[0] - nx, b[1] - nz], [a[0] - nx, a[1] - nz]],
                0.05, DARK, "Chain plate");
        }
    }
}

// ---------- rubber bands and zip ties ----------

function band(context is Context, id is Id, st is box, pts is array, r, rgb is array, name is string)
{
    for (var i = 0; i < size(pts) - 1; i += 1)
    {
        cyl(context, id, st, pts[i], pts[i + 1], r, rgb, name);
    }
}

// Closed band lying around an axis-aligned rectangle in the Y-Z plane, sheared in X
function wrapBand(context is Context, id is Id, st is box, x, shear, name is string)
{
    band(context, id, st, [[x - shear, -0.56, -0.34], [x + shear, 0.56, -0.34], [x + shear, 0.56, 0.62],
                [x - shear, -0.56, 0.62], [x - shear, -0.56, -0.34]], 0.045, TAN, name);
}

function buildBandsAndTies(context is Context, id is Id, st is box)
{
    // long twisted band pulling the two arms together
    for (var k in [-1, 0, 1])
    {
        var pts = [];
        for (var i = 0; i <= 12; i += 1)
        {
            const x = -1.75 + i * 3.5 / 12;
            const a = i * 45 * degree + k * 120 * degree;
            const amp = 0.07 * sin(i * 15 * degree);
            pts = append(pts, [x, 0.12 - 0.02 * i + amp * cos(a), 0.34 + amp * sin(a)]);
        }
        band(context, id, st, pts, 0.028, TAN, "Center rubber band");
    }
    for (var s in [-1, 1])
    {
        cyl(context, id, st, [s * 1.75, -0.27, 0.34], [s * 1.75, 0.27, 0.34], 0.06, STEEL, "Band anchor screw");
        wrapBand(context, id, st, s * POST_X, 0.14, "Post rubber band");
        wrapBand(context, id, st, s * (POST_X + 0.06), 0.1, "Post rubber band");
        const loop = cyl(context, id, st, [s * 2.0, -0.8, 0.45], [s * 2.2, -0.8, 0.45], 0.21, TAN, "Stop rubber band");
        const hole = cyl(context, id, st, [s * 1.95, -0.8, 0.45], [s * 2.25, -0.8, 0.45], 0.175, TAN, "tool");
        cut(context, id, st, loop, [hole]);
    }
    // pink knot on the left band
    cyl(context, id, st, [-2.33, -0.13, 0.62], [-2.21, -0.03, 0.72], 0.09, PINK, "Pink knot");
    cyl(context, id, st, [-2.27, -0.08, 0.67], [-2.05, 0.02, 0.7], 0.04, PINK, "Pink knot tail");

    // orange zip tie on the left arm's motor-side flange
    band(context, id, st, [[-2.55, 0.43, 0.2], [-2.55, 0.62, 0.2], [-2.55, 0.62, 0.36], [-2.55, 0.43, 0.36],
                [-2.55, 0.43, 0.2]], 0.055, ORANGE, "Orange zip tie");
    block(context, id, st, [-2.63, 0.58, 0.22], [-2.47, 0.75, 0.36], ORANGE, "Orange zip tie head");
    band(context, id, st, [[-2.55, 0.72, 0.29], [-2.55, 1.02, 0.34]], 0.05, ORANGE, "Orange zip tie tail");

    // black zip tie through the left arm web, and the loop round the left post
    block(context, id, st, [-3.02, -0.14, -0.254], [-2.72, 0.14, 0.0], BLACK, "Black zip tie head");
    block(context, id, st, [-3.3, -0.06, -0.254], [-3.02, 0.06, -0.2], BLACK, "Black zip tie tail");
    band(context, id, st, [[-2.42, -0.14, -0.9], [-1.95, -0.14, -0.9], [-1.95, -0.14, -0.34], [-2.42, -0.14, -0.34],
                [-2.42, -0.14, -0.9]], 0.045, BLACK, "Black zip tie loop");
}
