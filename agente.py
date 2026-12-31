import os
import time
import vtracer
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler
from PIL import Image
import pillow_heif

# Rutas de las carpetas
INPUT_DIR = "./bocetos_entrada"
OUTPUT_DIR = "./vectores_salida"

# Asegurar que existan
os.makedirs(INPUT_DIR, exist_ok=True)
os.makedirs(OUTPUT_DIR, exist_ok=True)

# Registrar soporte para HEIF/HEIC en Pillow
pillow_heif.register_heif_opener()

class VectorizerHandler(FileSystemEventHandler):
    def on_created(self, event):
        if event.is_directory:
            return
        
        filepath = event.src_path
        filename, ext = os.path.splitext(os.path.basename(filepath))
        ext_lower = ext.lower()
        
        # Filtro de formatos de imagen soportados
        if ext_lower in ['.jpg', '.jpeg', '.png', '.heic', '.heif']:
            print(f" Detected: {filename}{ext}... Vectorizing, please wait.")
            time.sleep(1.0) # Espera técnica para asegurar que el archivo se copió por completo
            
            # Si es HEIC, lo convertimos a JPG temporalmente para pasarlo a vtracer
            temp_jpg = None
            processing_path = filepath
            if ext_lower in ['.heic', '.heif']:
                try:
                    temp_jpg = os.path.join(INPUT_DIR, f"_temp_{filename}.jpg")
                    print(f" Converting HEIC to temporary JPG: {temp_jpg}")
                    image = Image.open(filepath)
                    image.save(temp_jpg, "JPEG")
                    processing_path = temp_jpg
                except Exception as heic_err:
                    print(f" Error converting HEIC {filename}: {heic_err}")
                    return
            
            output_path = os.path.join(OUTPUT_DIR, f"{filename}.svg")
            
            try:
                # Ejecutamos vtracer
                vtracer.convert_image_to_svg_py(
                    processing_path,
                    output_path,
                    colormode = 'color',        # 'color' permite conservar colores de la prenda
                    hierarchical = 'stacked',   # Mantiene las líneas limpias y rellenos
                    mode = 'spline',            # Usa curvas suaves en vez de esquinas duras
                    filter_speckle = 4,         # Limpia pequeños ruidos o motas
                    color_precision = 8,
                    layer_difference = 16,
                    corner_threshold = 60,
                    length_threshold = 4.0,
                    max_iterations = 10,
                    splice_threshold = 45,
                    path_precision = 2
                )
                print(f" Success! SVG saved at: {output_path}\n")
            except Exception as e:
                print(f" Error processing {filename}: {e}\n")
            finally:
                # Limpiar archivo temporal si existe
                if temp_jpg and os.path.exists(temp_jpg):
                    try:
                        os.remove(temp_jpg)
                    except Exception as rm_err:
                        print(f" Warning: Could not remove temporary file {temp_jpg}: {rm_err}")

if __name__ == "__main__":
    print("=============================================")
    print("   AI VECTOR AGENT IS RUNNING SUCCESSFULLY   ")
    print("=============================================")
    print(f" -> Drop your JPG/PNG/HEIC files in: {os.path.abspath(INPUT_DIR)}")
    print(f" -> Grab your SVGs from:            {os.path.abspath(OUTPUT_DIR)}")
    print(" Press Ctrl+C to stop the agent.\n")
    
    event_handler = VectorizerHandler()
    observer = Observer()
    observer.schedule(event_handler, path=INPUT_DIR, recursive=False)
    observer.start()
    
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\nStopping Agent. Goodbye!")
        observer.stop()
    observer.join()