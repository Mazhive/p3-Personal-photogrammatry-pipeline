# FILE: steps.py
# Command builders, exit code analyse, pre/post flight checks per pipeline stap

EXIT_CODE_ANALYSIS = {
    0:   "✅ Succesvol voltooid",
    1:   "❌ Algemene fout (exit code 1) — controleer de output hierboven",
    127: "❌ Command not found (exit code 127) — binary of library ontbreekt",
    137: "❌ Gedood door OOM Killer (exit code 137) — te weinig RAM",
    139: "❌ Segmentatiefout (exit code 139) — waarschijnlijk RAM gebrek",
    143: "❌ Gestopt met SIGTERM (exit code 143) — mogelijk handmatig afgebroken",
}

def analyze_code(code):
    """Vertaal exit code naar leesbare foutmelding."""
    return EXIT_CODE_ANALYSIS.get(code, f"❌ Onbekende fout (exit code {code})")


# ─── Command builders ────────────────────────────────────────────────
# Elke builder retourneert (naam, command_string, metadata_dict).
# metadata bevat _work_dir, inputs[], outputs[] voor pre/post checks.

def interface_step(d_base, mvs_dir, work_dir):
    """STAP 3: Converteer COLMAP sparse naar OpenMVS .mvs formaat."""
    cmd = f"{d_base} {mvs_dir}/InterfaceCOLMAP -i . -o model.mvs"
    return ("Interface", cmd, {
        "_work_dir": work_dir,
        "inputs": ["sparse"],
        "outputs": ["model.mvs"],
    })

def densify_step(d_base, mvs_dir, work_dir, roi_val, border_val,
                 res_level, fusion_views, threads):
    """STAP 4: Genereer dense point cloud uit .mvs bestand."""
    cmd = (f"{d_base} {mvs_dir}/DensifyPointCloud model.mvs "
           f"--estimate-roi {roi_val} --roi-border {border_val} "
           f"--resolution-level {res_level} --number-views {fusion_views} "
           f"--max-threads {threads}")
    return ("Densify", cmd, {
        "_work_dir": work_dir,
        "inputs": ["model.mvs"],
        "outputs": ["model_dense.mvs"],
    })

def reconstruct_step(d_base, mvs_dir, work_dir, spur, decimate, holes):
    """STAP 5: Bouw mesh uit dense point cloud."""
    cmd = (f"{d_base} {mvs_dir}/ReconstructMesh model_dense.mvs "
           f"--remove-spurious {spur} --decimate {decimate} "
           f"--close-holes {holes} -o model_dense_mesh.ply")
    return ("Reconstruct", cmd, {
        "_work_dir": work_dir,
        "inputs": ["model_dense.mvs"],
        "outputs": ["model_dense_mesh.ply"],
    })

def refine_step(d_base, mvs_dir, work_dir, scales, decimate):
    """STAP 6 (optioneel): Verfijn mesh geometrie."""
    cmd = (f"{d_base} {mvs_dir}/RefineMesh model_dense.mvs "
           f"--mesh-file model_dense_mesh.ply "
           f"--scales {scales} --decimate {decimate} -o model_refined.ply")
    return ("Refine", cmd, {
        "_work_dir": work_dir,
        "inputs": ["model_dense.mvs", "model_dense_mesh.ply"],
        "outputs": ["model_refined.ply"],
    })

def texture_step(d_base, mvs_dir, work_dir, mesh_file):
    """STAP 7: Genereer finale OBJ met texture."""
    cmd = (f"{d_base} {mvs_dir}/TextureMesh model_dense.mvs "
           f"--mesh-file {mesh_file} --export-type obj -o model_final.obj")
    return ("Texture", cmd, {
        "_work_dir": work_dir,
        "inputs": ["model_dense.mvs", mesh_file],
        "outputs": ["model_final.obj"],
    })
