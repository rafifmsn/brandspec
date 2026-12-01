# Archetype Craft and 50-Mark Design Taxonomy

Use this reference when designing bespoke marks or building a multi-mark archetype library in `brandspec`.
The goal is studio-grade monochrome logomarks with optical balance, intentional negative space, and crisp 16px legibility.

## Curated Reference Benchmarks

Study these 14 vetted specs in `src/brandspec/engines/mark/archetypes/` before authoring new archetypes:

- `canyon-cube.json`: Isometric cutaway cube with shaded side walls, sunlit negative-space top rim, and nested core.
- `faceted-crystal.json`: Asymmetric 3D octahedron with a sunlit hollow upper-left facet and mitered bevel seams.
- `pleated-fold.json`: Three-panel angled architectural facade with sunlit vertical creases.
- `portal-shadow.json`: Standing archway casting a grounded 30-degree shadow pierced by the matching doorway light beam.
- `gallery-corridor.json`: Off-center perspective receding archway tunnel with balanced clearance on both legs.
- `spiral-aperture.json`: Solid torus sliced cleanly from inner void to outer rim by three exact circular spiral channels.
- `woven-aperture.json`: Four-fold chamfered trapezoids framing a rotated square void.
- `pinwheel.json`: Four quarter-discs (`fill_sector: true`) offset around a central square channel.
- `bauhaus-tiles.json`: 2x2 quarter-disc module alternating inward and outward arcs for rotational rhythm.
- `split-orbit.json`: Single disc split vertically and sheared into dynamic opposing halves.
- `lens-propeller.json`: Three overlapping vesica lenses (`circle` + `clip_to: circle`) united cleanly at the hub with zero floating blades.
- `leaf-vein.json`: Diagonal vesica lens split by one rounded channel stopping short of the tip.
- `xor-meet.json`: Circle and rounded square combined with `op: "xor"` so the overlap becomes the focal point.
- `arc-x.json`: Tapered slanted stroke crossed by an exact two-circle crescent trajectory (`halo_join: "miter"`).

Note on legacy fixtures: `ribbon-weave.json`, `iso-impossible.json`, and `halftone-matrix.json` are referenced by automated tests and must remain valid on disk, but do not model new archetypes on dense halftone matrices, fine line screens, or cramped weaves.

## High-Craft Boolean Construction Recipes

### 1. Exact Circle-Pair Crescents and Tapered Sweeps
Never approximate a curved tapered blade with manual polygon points.
Build it from two circles passing through the same two endpoints:
- Layer 1 (`unite`): smaller radius `circle` forming the outer convex curve.
- Layer 2 (`subtract`, `halo_targets: ["layer-1"]`): larger radius `circle` offset along the same axis to carve the inner concave curve.
- Adjust the two centers so the crescent tapers smoothly to crisp tips without razor-thin pixel slivers (`tiny_island_count == 0`).

### 2. Vesica Lenses and Connected Petals
A vesica lens is `circle(c1, r)` with `clip_to: [circle(c2, r)]`.
For rotational marks (`symmetry: {"type": "rotate", "count": 3|4}`), place the lens center close enough to `[0, 0]` that the inner tips overlap slightly at the hub (`island_count == 1`) instead of floating awkwardly apart.

### 3. Implied 3D Shading Without Grays or Hairlines
Monochrome marks imply volume and light using three bold techniques that survive 16px:
- **Sunlit frame + shaded walls**: Render shadow walls as solid filled polygons (`width: 0`) separated by uniform `0.36` to `0.42` unit seams, and leave the sunlit top face white framed by a bold rim (see `canyon-cube.json`).
- **Cast shadow geometry**: Pair an upright architectural silhouette with a 30-degree skewed ground polygon whose cutouts mirror the opening in the upright shape (see `portal-shadow.json`).
- **Alternating folded planes**: Place 2 to 4 slanted parallelograms or trapezoids separated by uniform `0.55` to `0.75` unit vertical or diagonal creases (see `pleated-fold.json`).

### 4. Exact Torus Slicing
Start from a single bold `ring` (`outer_radius: 3.4` to `3.6`, `inner_radius: 1.1` to `1.5`), then `subtract` rotated `arc_band` channels (`width: 0.40` to `0.50`) whose geometry starts strictly inside `inner_radius` and exits strictly past `outer_radius`.
This guarantees all resulting blades share a unified outer circle and inner hub.

### 5. Exact Tangent Joints
When joining two `arc_band` segments without a kink, verify that their centers and join point are collinear:
- Vertical tangent at `[0, 0]`: centers on the x-axis `[-r, 0]` (ending at `90` deg) and `[r, 0]` (starting at `270` deg).
- 45-degree tangent at `[0, 0]`: centers on the diagonal `[-d, -d]` and `[d, d]` with `r = d * sqrt(2)`.

## 10 Conceptual Families for Building a 50-Archetype Library

When generating 50 diverse archetypes, work in **5 batches of 10** (picking 1 fresh concept from each of the 10 families per batch) so no batch collapses into variations of one idea:

1. **Isometric & Cutaway Volumes**: Cutaway cubes, stepped plinths, hollow monoliths, notched hex prisms, split polyhedra, interlocking L-blocks.
2. **Architectural Perspective & Cast Shadows**: Receding corridors, sunlit thresholds, cast-shadow portals, cantilevered towers, buttress silhouettes, perspective courtyards.
3. **Folded Planes & Origami**: Pleated facades, folded corners, mitered Z-bridges, creased ribbons, origami diamonds, stepped canopies.
4. **Circle-Pair Sweeps & Trajectories**: Asymmetric crescent arcs, swept orbital slashes, tapered wings, curved beaks, aerodynamic prows, tension hooks.
5. **Vesica & Intersecting Circles**: Connected lens propellers, split botanical leaves, dual-circle vaults, triple-lens clovers, eclipse overlaps, nested almonds.
6. **Torus Slices & Rotational Apertures**: Circular-cut spiral rotors, chamfered square apertures, split-ring dials, staggered arc rings, interlocking C-brackets, kinetic irises (3 to 6 bold blades max).
7. **Quarter-Disc & Bauhaus Modular Grids**: Pinwheels, alternating 2x2 arc tiles, staggered semicircles, sliding discs, quarter-circle arches, asymmetric tile mosaics.
8. **Figure-Ground Inversion (`xor` & Negative Duals)**: Circle-square `xor` intersections, negative-space chevrons, dual-reading silhouettes, inverse corner locks, hidden central voids.
9. **Mitered Ribbons & Structural Knots**: Continuous stadium chain weaves, 3-fold open-center isometric loops, over-under diagonal capsules, folded figure-eight bands, opposing J-hooks.
10. **Sculpted Abstract Monograms**: Swept two-circle dynamic letterforms, architectural negative-space monograms, cantilevered dual-primitive initials, and ligature interlocks (never plain geometric fonts with a single cut).

## 6-Point Batch Audit Gate

Before keeping any mark or presenting a contact sheet, render each batch of 10 with four views per card (320px positive, 52px inverted on `#111111`, 32px, and 16px) and verify every mark against all six checks:

1. **Zero UI-icon or clipart reading**: Does it look like a settings gear, Wi-Fi icon, play button, sparkle, send arrow, or layers icon? If yes, delete and replace.
2. **Zero plain-letter laziness**: Does it read as a standard alphabet glyph with one arbitrary cut? If yes, sculpt custom tension or replace.
3. **16px silhouette survival**: At 16px, do all gaps stay open and does the outer silhouette remain distinct? If anything blurs to gray or collapses, thicken strokes or widen gaps (`>= 0.36u`).
4. **Dark-mode inversion balance**: In the `#111111` inverted tile, do the white positive shapes still feel anchored and balanced without looking hollow or fragile?
5. **Element cohesion**: Are there 1 to 3 cohesive forms (or one unified symmetric module) with no disconnected stray specks or accidental-looking gaps?
6. **Metrics pass**: Does `analyze_compiled` pass with `tiny_island_count == 0`, `0.22 <= ink_ratio <= 0.68`, `bbox_aspect <= 2.0`, and deterministic SVG output?
