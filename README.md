# ✨ Vecto Studio | Vectorizador Profesional para Diseñadores ⚡

<p align="center">
  <img src="https://img.shields.io/badge/Version-2.0-1D1D1F?style=for-the-badge" alt="Version">
  <img src="https://img.shields.io/badge/Backend-Python%20%7C%20Flask-0071E3?style=for-the-badge&logo=python&logoColor=white" alt="Python">
  <img src="https://img.shields.io/badge/Engine-VTracer%20%7C%20Rust-FF3B30?style=for-the-badge" alt="Engine">
  <img src="https://img.shields.io/badge/Deploy-Vercel-000000?style=for-the-badge&logo=vercel&logoColor=white" alt="Vercel">
</p>

```text
    ██╗   ██╗███████╗ ██████╗████████╗ ██████╗ 
    ██║   ██║██╔════╝██╔════╝╚══██╔══╝██╔═══██╗
    ██║   ██║█████╗  ██║        ██║   ██║   ██║
    ╚██╗ ██╔╝██╔══╝  ██║        ██║   ██║   ██║
     ╚████╔╝ ███████╗╚██████╗   ██║   ╚██████╔╝
      ╚═══╝  ╚══════╝ ╚═════╝   ╚═╝    ╚═════╝ 

     [ Studio Garment & Design Vectorizer | By: Matías Henao ]
-----------------------------------------------------------------
```

## 💡 ¿Qué es Vecto Studio?
**Vecto Studio** es una aplicación web de vectorización profesional pensada para **diseñadores de moda, diseñadores gráficos e ilustradores**. Impulsada por **VTracer (Rust)** y una arquitectura serverless sin estado, convierte fotografías de prendas, bocetos en papel, ilustraciones y logotipos en **vectores SVG limpios y escalables**, listos para abrir directamente en **Adobe Illustrator, Figma, CLO3D, Inkscape o CorelDRAW**.

🌐 **Demo en vivo:** [https://vecto-studio.vercel.app](https://vecto-studio.vercel.app)

---

## ✨ Funciones Principales

* **🎯 5 Perfiles Inteligentes de Diseño:** *Prenda a Color*, *Boceto / Ficha Técnica*, *Ilustración Plana*, *Logo / Icono* y *Alta Fidelidad*.
* **🧼 Limpieza de Boceto y Fondo Transparente:** Convierte fotos de dibujos hechos a lápiz o tinta en papel en trazos vectoriales limpios sin fondo blanco.
* **🎨 Paleta de Color Automática:** Extrae los colores dominantes del vector generado y permite copiar cada código `#HEX` con un clic.
* **📐 Modo Trazado (Wireframe `Y`):** Inspecciona los nodos y curvas Bézier reales como en Adobe Illustrator (`Cmd+Y`).
* **⚖️ Comparador Interactivo + Zoom y Paneo:** Desliza la cortina comparativa, haz zoom con la rueda del mouse y cambia el fondo del lienzo (cuadrícula transparente, papel blanco u oscuro).
* **📋 Flujo Rápido para Diseñadores:** Pega imágenes directo desde el portapapeles (`Cmd/Ctrl + V`), copia el código SVG para pegarlo en Figma o exporta en **SVG** y **PNG HD (2×)**.
* **📱 Soporte Nativo de iPhone (HEIC/HEIF):** Corrección automática de orientación EXIF y compresión inteligente antes de subir.
* **☀️ / 🌙 Interfaz Minimalista Estilo Apple:** Modo claro y modo oscuro con paneles translúcidos.
* **📂 Agente Local Opcional (`agente.py`):** Script CLI con `watchdog` para vectorización automática por carpetas en local.

---

## 🚀 Instalación rápida (Local)

```bash
# Clonar repositorio
git clone https://github.com/matiashenaol/vecto-studio.git
cd vecto-studio

# Crear entorno virtual e instalar dependencias
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Ejecutar la aplicación web
python app.py
```

Abre en tu navegador: `http://localhost:5001`

---

## 😶‍🌫️ FINNN
> *"Donde el diseño y el código se encuentran. Transformando bocetos físicos en vectores listos para producción."*
