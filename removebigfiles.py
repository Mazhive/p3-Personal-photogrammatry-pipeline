import sys
import subprocess
import os

def detect_os():
    platform = sys.platform.lower()
    if platform.startswith("win"):
        return "Windows"
    elif platform.startswith("linux"):
        return "Linux"
    return "Other"

def execute_cross_platform_rm(bash_file_name):
    """
    Leest een bash script in de huidige map, extraheert rm commando's
    en voert deze uit relatief aan de huidige werkmap.
    """
    # De map waar het Python script wordt gestart (onze root)
    root_dir = os.getcwd()
    
    # Pad naar het bash bestand zelf (moet in dezelfde map staan)
    bash_script_path = os.path.join(root_dir, bash_file_name)

    if not os.path.exists(bash_script_path):
        print(f"Fout: Script '{bash_file_name}' niet gevonden in {root_dir}")
        return

    os_type = detect_os()
    print(f"Systeem: {os_type} | Root: {root_dir}")

    with open(bash_script_path, 'r') as file:
        for line in file:
            line = line.strip()
            
            # Alleen regels verwerken die met rm beginnen
            if line.startswith("rm "):
                # Haal het pad op en negeer eventuele flags zoals -rf
                parts = line.split()
                raw_path = next((p for p in parts[1:] if not p.startswith("-")), None)

                if raw_path:
                    # Maak het pad relatief: verwijder '/' aan het begin indien aanwezig
                    clean_path = raw_path.lstrip('/')
                    
                    # Combineer root met het relatieve pad
                    full_target_path = os.path.join(root_dir, clean_path)
                    
                    # Normaliseer (zet / om naar \ op Windows)
                    final_path = os.path.normpath(full_target_path)

                    if os_type == "Windows":
                        # Gebruik 'del' voor bestanden op Windows
                        cmd = f'del /f /q "{final_path}"'
                    else:
                        # Gebruik 'rm' op Linux
                        cmd = f'rm -f "{final_path}"'

                    print(f"Uitvoeren: {cmd}")
                    
                    try:
                        # Voer uit vanuit de root context
                        subprocess.run(cmd, shell=True, check=True, cwd=root_dir)
                    except subprocess.CalledProcessError as e:
                        print(f"Kon {final_path} niet verwijderen.")

if __name__ == "__main__":
    # De naam van je bash file die in dezelfde map staat
    execute_cross_platform_rm("removebigfiles.sh")
