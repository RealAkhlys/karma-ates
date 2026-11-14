import aspose.threed as a3d
import os

# Immutable type olduğu için property yerine setter metodunu kullanıyoruz
a3d.TrialException.set_suppress_trial_exception(True)

INPUT_FBX = "International Space Station (ISS) (E) [internal].fbx"
OUTPUT_GLB = "ISS_Internal.glb"

def convert_fbx_to_glb(input_path, output_path):
    if not os.path.exists(input_path):
        print(f"[HATA] '{input_path}' dosyası bulunamadı. Dosya adını kontrol edin.")
        return

    print(f"'{input_path}' yükleniyor ve analiz ediliyor...")
    scene = a3d.Scene.from_file(input_path)

    save_options = a3d.formats.GltfSaveOptions(a3d.FileFormat.GLTF2_BINARY)
    save_options.embed_assets = True

    print(f"'{output_path}' formatına dönüştürülüyor...")
    scene.save(output_path, save_options)
    
    size_mb = os.path.getsize(output_path) / (1024 * 1024)
    print(f"[BAŞARILI] Dönüştürme tamamlandı! Dosya: {output_path} ({size_mb:.2f} MB)")

if __name__ == "__main__":
    convert_fbx_to_glb(INPUT_FBX, OUTPUT_GLB)