# SkadisPanelGenerator.py
# Fusion 360 Script
#
# Generates a Skådis-compatible perforated panel with:
# - configurable panel width / height / thickness (mm)
# - vertical rounded slots (5.2 x 15.2 mm)
# - 40 mm pitch, every second row offset by 20 mm
# - no half-slots at the edges
# - 0.8 mm fillet on long slot sides
# - 1.0 mm fillet on outer panel edges
#
# Author: (dein Name)
# License: MIT

import adsk.core, adsk.fusion, traceback, math

def run(context):
    ui = None
    try:
        app = adsk.core.Application.get()
        ui  = app.userInterface

        design = adsk.fusion.Design.cast(app.activeProduct)
        if not design:
            ui.messageBox("Please open or create a design first.")
            return

        root = design.rootComponent

        # ---------------------------
        # User input helpers
        # ---------------------------
        def ask_float(msg, title, default):
            txt, cancelled = ui.inputBox(msg, title, default)
            if cancelled:
                raise RuntimeError("Aborted by user")
            txt = txt.replace(',', '.')
            return float(txt)

        # ---------------------------
        # Inputs (mm)
        # ---------------------------
        panel_width_mm  = ask_float("Panel width (mm):",  "Skådis Panel", "205")
        panel_height_mm = ask_float("Panel height (mm):", "Skådis Panel", "265")
        thickness_mm    = ask_float("Thickness (mm):",    "Skådis Panel", "4")

        # Fixed Skådis geometry (mm)
        slot_width_mm   = 5.2     # slot width
        slot_length_mm  = 15.2    # total slot length
        pitch_mm        = 40.0    # grid pitch
        offset_mm       = 20.0    # offset of every second row

        # Fillets
        fillet_slot_mm  = 0.8     # long sides of slots
        fillet_panel_mm = 1.0     # outer panel perimeter

        if panel_width_mm < pitch_mm or panel_height_mm < pitch_mm:
            ui.messageBox("Panel too small for a Skådis grid (40 mm pitch).")
            return

        # Fusion internal units: cm
        mm_to_cm = 0.1

        pw = panel_width_mm  * mm_to_cm
        ph = panel_height_mm * mm_to_cm
        th = thickness_mm    * mm_to_cm

        slot_w = slot_width_mm  * mm_to_cm
        slot_l = slot_length_mm * mm_to_cm
        pitch  = pitch_mm       * mm_to_cm
        offset = offset_mm      * mm_to_cm

        sketches = root.sketches
        xy_plane = root.xYConstructionPlane

        # ---------------------------
        # Base panel
        # ---------------------------
        base_sk = sketches.add(xy_plane)
        base_lines = base_sk.sketchCurves.sketchLines

        half_w = pw / 2.0
        half_h = ph / 2.0

        p1 = adsk.core.Point3D.create(-half_w, -half_h, 0)
        p2 = adsk.core.Point3D.create( half_w, -half_h, 0)
        p3 = adsk.core.Point3D.create( half_w,  half_h, 0)
        p4 = adsk.core.Point3D.create(-half_w,  half_h, 0)

        base_lines.addByTwoPoints(p1, p2)
        base_lines.addByTwoPoints(p2, p3)
        base_lines.addByTwoPoints(p3, p4)
        base_lines.addByTwoPoints(p4, p1)

        if base_sk.profiles.count == 0:
            ui.messageBox("No base profile found.")
            return

        base_prof = base_sk.profiles[0]
        extrudes = root.features.extrudeFeatures

        ext = extrudes.addSimple(
            base_prof,
            adsk.core.ValueInput.createByReal(th),
            adsk.fusion.FeatureOperations.NewBodyFeatureOperation
        )

        panel_body = ext.bodies[0]

        # ---------------------------
        # Slot sketch (front side)
        # ---------------------------
        slot_sk = sketches.add(xy_plane)
        slot_lines = slot_sk.sketchCurves.sketchLines
        slot_arcs  = slot_sk.sketchCurves.sketchArcs

        # Slot geometry (vertical capsule)
        radius = slot_w / 2.0
        center_dist_mm = slot_length_mm - slot_width_mm
        center_dist = center_dist_mm * mm_to_cm
        half_center = center_dist / 2.0

        # Number of rows/cols from overall panel dimensions
        rows = int(panel_height_mm // pitch_mm)
        cols = int(panel_width_mm  // pitch_mm)

        if rows < 1 or cols < 1:
            ui.messageBox("Not enough room for at least one full slot.")
            return

        # Center the grid on the panel
        x0 = -((cols - 1) * pitch) / 2.0
        y0 = -((rows - 1) * pitch) / 2.0

        for r in range(rows):
            cy = y0 + r * pitch
            for c in range(cols):
                cx = x0 + c * pitch

                # offset every second row
                if r % 2 == 1:
                    cx += offset

                # top/bottom centers of the slot
                top_cy    = cy + half_center
                bottom_cy = cy - half_center

                # full slot must fit inside the panel
                if cx - radius < -half_w or cx + radius > half_w:
                    continue
                if bottom_cy - radius < -half_h or top_cy + radius > half_h:
                    continue

                top_center    = adsk.core.Point3D.create(cx, top_cy, 0)
                bottom_center = adsk.core.Point3D.create(cx, bottom_cy, 0)

                top_left     = adsk.core.Point3D.create(cx - radius, top_cy, 0)
                top_right    = adsk.core.Point3D.create(cx + radius, top_cy, 0)
                bottom_left  = adsk.core.Point3D.create(cx - radius, bottom_cy, 0)
                bottom_right = adsk.core.Point3D.create(cx + radius, bottom_cy, 0)

                # two vertical lines
                slot_lines.addByTwoPoints(bottom_left, top_left)
                slot_lines.addByTwoPoints(top_right, bottom_right)

                # top arc (outside)
                slot_arcs.addByCenterStartSweep(
                    top_center,
                    top_left,
                    -math.pi
                )
                # bottom arc (outside)
                slot_arcs.addByCenterStartSweep(
                    bottom_center,
                    bottom_left,
                    math.pi
                )

        if slot_sk.profiles.count == 0:
            ui.messageBox("No slot profiles found.")
            return

        slot_profiles = adsk.core.ObjectCollection.create()
        for prof in slot_sk.profiles:
            slot_profiles.add(prof)

        cut_input = extrudes.createInput(
            slot_profiles,
            adsk.fusion.FeatureOperations.CutFeatureOperation
        )

        cut_input.setOneSideExtent(
            adsk.fusion.DistanceExtentDefinition.create(
                adsk.core.ValueInput.createByReal(th + 0.1)
            ),
            adsk.fusion.ExtentDirections.PositiveExtentDirection
        )
        extrudes.add(cut_input)

        # ---------------------------
        # Fillets
        # ---------------------------
        fillet_feats = root.features.filletFeatures

        # Slot fillets (long vertical edges inside the panel)
        slot_fillet_input = fillet_feats.createInput()
        slot_edges = adsk.core.ObjectCollection.create()

        for edge in panel_body.edges:
            p1 = edge.startVertex.geometry
            p2 = edge.endVertex.geometry
            dx = abs(p1.x - p2.x)
            dy = abs(p1.y - p2.y)

            # vertical edges (slot sides): tall in Y, small in X
            if dy > dx * 4 and dy > (slot_l / 3.0):
                # avoid outer frame edges
                if abs(p1.x) < half_w * 0.99 and abs(p2.x) < half_w * 0.99:
                    slot_edges.add(edge)

        if slot_edges.count > 0:
            slot_fillet_input.addConstantRadiusEdgeSet(
                slot_edges,
                adsk.core.ValueInput.createByReal(fillet_slot_mm * mm_to_cm),
                True
            )
            fillet_feats.add(slot_fillet_input)

        # Panel outer fillets (frame)
        outer_fillet_input = fillet_feats.createInput()
        outer_edges = adsk.core.ObjectCollection.create()

        for e in panel_body.edges:
            p1 = e.startVertex.geometry
            p2 = e.endVertex.geometry
            if (abs(p1.x) >= half_w * 0.999 or abs(p2.x) >= half_w * 0.999 or
                abs(p1.y) >= half_h * 0.999 or abs(p2.y) >= half_h * 0.999):
                outer_edges.add(e)

        if outer_edges.count > 0:
            outer_fillet_input.addConstantRadiusEdgeSet(
                outer_edges,
                adsk.core.ValueInput.createByReal(fillet_panel_mm * mm_to_cm),
                True
            )
            fillet_feats.add(outer_fillet_input)

        ui.messageBox(
            f"Skådis panel created:\n"
            f"{panel_width_mm:.1f} x {panel_height_mm:.1f} mm, t={thickness_mm:.1f} mm"
        )

    except RuntimeError as e:
        if ui:
            ui.messageBox(str(e))
    except:
        if ui:
            ui.messageBox("Error:\n{}".format(traceback.format_exc()))

def stop(context):
    pass
