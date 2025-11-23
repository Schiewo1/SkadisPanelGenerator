import adsk.core, adsk.fusion, traceback, math

def run(context):
    ui = None
    try:
        app = adsk.core.Application.get()
        ui  = app.userInterface

        design = adsk.fusion.Design.cast(app.activeProduct)
        if not design:
            ui.messageBox("Bitte zuerst ein Design öffnen.")
            return

        root = design.rootComponent

        # ===========================
        #   EINGABEN
        # ===========================
        def ask_float(msg, title, default):
            txt, cancelled = ui.inputBox(msg, title, default)
            if cancelled:
                raise RuntimeError("Abgebrochen")
            txt = txt.replace(',', '.')
            return float(txt)

        pw_mm = ask_float("Panel BREITE (mm):", "SKÅDIS Panel", "205")
        ph_mm = ask_float("Panel HÖHE (mm):",   "SKÅDIS Panel", "265")
        t_mm  = ask_float("DICKE (mm):",        "SKÅDIS Panel", "4")

        # Lochanzahl (0 / 4 / 6 / 8)
        hole_mode_str, cancelled = ui.inputBox(
            "Wieviele Montage-Löcher?\n\n"
            "Zulässige Werte:\n"
            "  0 = keine Löcher\n"
            "  4 = nur Ecken\n"
            "  6 = Ecken + lange Seiten Mitte\n"
            "  8 = Ecken + alle Seiten Mitte",
            "Montagelöcher",
            "8"
        )
        if cancelled:
            raise RuntimeError("Abgebrochen")

        hole_mode_str = hole_mode_str.strip()
        try:
            hole_mode = int(hole_mode_str)
        except ValueError:
            raise RuntimeError("Ungültige Lochzahl. Erlaubt sind 0, 4, 6 oder 8.")

        if hole_mode not in (0, 4, 6, 8):
            raise RuntimeError("Ungültige Lochzahl. Erlaubt sind 0, 4, 6 oder 8.")

        # Lochdurchmesser nur abfragen, wenn überhaupt Löcher gesetzt werden
        hole_d_mm = 0.0
        hole_margin_mm = 10.0  # Abstand von Außenkante zur Lochmitte

        if hole_mode != 0:
            hole_d_mm = ask_float("Loch-Durchmesser (mm):", "Montagelöcher", "3.0")
            if hole_d_mm <= 0:
                raise RuntimeError("Loch-Durchmesser muss > 0 sein.")

        # SKÅDIS Maße
        slot_w_mm   = 5.2
        slot_l_mm   = 15.2
        pitch_mm    = 40
        offset_mm   = 20

        # Fillets
        fillet_slot_mm  = 0.8   # Schlitze
        panel_corner_mm = 3.0   # NUR Ecken (im Sketch)

        if pw_mm < pitch_mm or ph_mm < pitch_mm:
            ui.messageBox("Panel zu klein für SKÅDIS Raster.")
            return

        # Konvertierung in cm
        mm = 0.1
        pw = pw_mm * mm
        ph = ph_mm * mm
        t  = t_mm  * mm

        slot_w = slot_w_mm * mm
        slot_l = slot_l_mm * mm
        pitch  = pitch_mm  * mm
        offset = offset_mm * mm

        # ===========================
        #   GRUNDPLATTE mit runden Ecken
        # ===========================
        sk = root.sketches.add(root.xYConstructionPlane)
        ls = sk.sketchCurves.sketchLines
        arcs = sk.sketchCurves.sketchArcs

        hw = pw/2
        hh = ph/2

        p1 = adsk.core.Point3D.create(-hw, -hh, 0)
        p2 = adsk.core.Point3D.create( hw, -hh, 0)
        p3 = adsk.core.Point3D.create( hw,  hh, 0)
        p4 = adsk.core.Point3D.create(-hw,  hh, 0)

        l1 = ls.addByTwoPoints(p1, p2)
        l2 = ls.addByTwoPoints(p2, p3)
        l3 = ls.addByTwoPoints(p3, p4)
        l4 = ls.addByTwoPoints(p4, p1)

        if panel_corner_mm > 0:
            r = panel_corner_mm * mm
            arcs.addFillet(l1, p2, l2, p2, r)  # unten rechts
            arcs.addFillet(l2, p3, l3, p3, r)  # oben rechts
            arcs.addFillet(l3, p4, l4, p4, r)  # oben links
            arcs.addFillet(l4, p1, l1, p1, r)  # unten links

        if sk.profiles.count == 0:
            ui.messageBox("Keine Grundplatte gefunden.")
            return

        base_prof = sk.profiles[0]
        extr = root.features.extrudeFeatures
        ext = extr.addSimple(base_prof,
                             adsk.core.ValueInput.createByReal(t),
                             adsk.fusion.FeatureOperations.NewBodyFeatureOperation)

        panel = ext.bodies[0]

        # ===========================
        #   SCHLITZE (Originalraster)
        # ===========================
        slot_sk = root.sketches.add(root.xYConstructionPlane)
        slines = slot_sk.sketchCurves.sketchLines
        sarcs  = slot_sk.sketchCurves.sketchArcs
        circles = slot_sk.sketchCurves.sketchCircles

        radius = slot_w/2
        center_dist_mm = slot_l_mm - slot_w_mm
        center_dist = center_dist_mm * mm
        half_cd = center_dist/2

        rows = int(ph_mm // pitch_mm)
        cols = int(pw_mm // pitch_mm)

        x0 = -((cols-1)*pitch)/2
        y0 = -((rows-1)*pitch)/2

        for r in range(rows):
            cy = y0 + r*pitch
            for c in range(cols):
                cx = x0 + c*pitch
                if r % 2 == 1:
                    cx += offset

                # Schlitz oben/unten Mitte
                top_cy    = cy + half_cd
                bottom_cy = cy - half_cd

                # Grenzcheck – nur vollständige Schlitze
                if cx-radius < -hw or cx+radius > hw:
                    continue
                if bottom_cy-radius < -hh or top_cy+radius > hh:
                    continue

                top_center    = adsk.core.Point3D.create(cx, top_cy, 0)
                bottom_center = adsk.core.Point3D.create(cx, bottom_cy, 0)

                tl = adsk.core.Point3D.create(cx-radius, top_cy, 0)
                tr = adsk.core.Point3D.create(cx+radius, top_cy, 0)
                bl = adsk.core.Point3D.create(cx-radius, bottom_cy, 0)
                br = adsk.core.Point3D.create(cx+radius, bottom_cy, 0)

                # vertikale Außenlinien
                slines.addByTwoPoints(bl, tl)
                slines.addByTwoPoints(tr, br)

                # obere Rundung
                sarcs.addByCenterStartSweep(
                    top_center,
                    tl,
                    -math.pi
                )
                # untere Rundung
                sarcs.addByCenterStartSweep(
                    bottom_center,
                    bl,
                    math.pi
                )

        # ===========================
        #   MONTAGE-LÖCHER (0 / 4 / 6 / 8)
        # ===========================
        if hole_mode != 0:
            hole_r = (hole_d_mm * mm) / 2.0
            hx = hw - hole_margin_mm * mm
            hy = hh - hole_margin_mm * mm

            hole_centers = []

            # Ecken immer, wenn >= 4
            if hole_mode >= 4:
                hole_centers.extend([
                    adsk.core.Point3D.create( hx,  hy, 0),
                    adsk.core.Point3D.create(-hx,  hy, 0),
                    adsk.core.Point3D.create( hx, -hy, 0),
                    adsk.core.Point3D.create(-hx, -hy, 0),
                ])

            # lange Seite in mm
            long_is_width = pw_mm > ph_mm  # True = Breite länger, False = Höhe länger

            if hole_mode == 6:
                if long_is_width:
                    # Panel breiter -> lange Seiten oben/unten
                    hole_centers.extend([
                        adsk.core.Point3D.create( 0,  hy, 0),
                        adsk.core.Point3D.create( 0, -hy, 0),
                    ])
                else:
                    # Panel höher -> lange Seiten links/rechts
                    hole_centers.extend([
                        adsk.core.Point3D.create( hx,  0, 0),
                        adsk.core.Point3D.create(-hx,  0, 0),
                    ])

            elif hole_mode == 8:
                # alle Mittellöcher
                hole_centers.extend([
                    adsk.core.Point3D.create( 0,  hy, 0),
                    adsk.core.Point3D.create( 0, -hy, 0),
                    adsk.core.Point3D.create( hx,  0, 0),
                    adsk.core.Point3D.create(-hx,  0, 0),
                ])

            for cpt in hole_centers:
                circles.addByCenterRadius(cpt, hole_r)

        if slot_sk.profiles.count == 0:
            ui.messageBox("Keine Schlitze/Löcher gefunden.")
            return

        # ===========================
        #   AUSSCHNEIDEN (Schlitze + Löcher)
        # ===========================
        extr = root.features.extrudeFeatures
        profs = adsk.core.ObjectCollection.create()
        for p in slot_sk.profiles:
            profs.add(p)

        cuti = extr.createInput(profs, adsk.fusion.FeatureOperations.CutFeatureOperation)
        cuti.setOneSideExtent(
            adsk.fusion.DistanceExtentDefinition.create(adsk.core.ValueInput.createByReal(t+0.1)),
            adsk.fusion.ExtentDirections.PositiveExtentDirection
        )
        extr.add(cuti)

        # ===========================
        #   SLOT-FILLETS 0.8 mm
        # ===========================
        fe = root.features
        fillet = fe.filletFeatures
        slot_fillet = fillet.createInput()

        slot_edges = adsk.core.ObjectCollection.create()

        for edge in panel.edges:
            p1 = edge.startVertex.geometry
            p2 = edge.endVertex.geometry
            dx = abs(p1.x - p2.x)
            dy = abs(p1.y - p2.y)
            # Vertikale Kanten: dy >> dx
            if dy > dx*4 and dy > (slot_l/3):
                if abs(p1.x) < hw*0.99 and abs(p2.x) < hw*0.99:
                    slot_edges.add(edge)

        if slot_edges.count > 0:
            slot_fillet.addConstantRadiusEdgeSet(
                slot_edges,
                adsk.core.ValueInput.createByReal(fillet_slot_mm * mm),
                True
            )
            fillet.add(slot_fillet)

        # Keine Außen-Fillets mehr – Ecken kommen aus dem Sketch

        msg = f"{pw_mm:.1f} x {ph_mm:.1f} mm, t={t_mm:.1f} mm\n"
        if hole_mode != 0:
            msg += f"Löcher: {hole_mode} (Ø {hole_d_mm:.1f} mm)"
        else:
            msg += "Keine Montagelöcher."
        ui.messageBox("SKÅDIS Panel fertig:\n" + msg)

    except RuntimeError as e:
        if ui:
            ui.messageBox(str(e))
    except:
        if ui:
            ui.messageBox(traceback.format_exc())

def stop(context):
    pass
