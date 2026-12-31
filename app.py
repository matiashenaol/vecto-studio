import os
import re
import uuid
import socket
import ipaddress
import tempfile
import base64
import urllib.request
import urllib.parse
from collections import Counter
from flask import Flask, request, jsonify, render_template, Response
import vtracer
from PIL import Image, ImageOps, ImageEnhance, ImageFilter, ImageChops

try:
    import pillow_heif
    pillow_heif.register_heif_opener()
    HEIF_SUPPORTED = True
except ImportError:
    HEIF_SUPPORTED = False

app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 15 * 1024 * 1024  # 15 MB local limit (client compresses for Vercel 4.5MB)

ALLOWED_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.webp', '.bmp', '.gif', '.heic', '.heif'}


def clamp(val, min_val, max_val):
    return max(min_val, min(val, max_val))


def is_safe_public_url(url):
    """Validates http/https URL and blocks loopback/private/link-local hosts (SSRF protection)."""
    try:
        parsed = urllib.parse.urlparse(url)
        if parsed.scheme not in ('http', 'https') or not parsed.hostname:
            return False
        infos = socket.getaddrinfo(parsed.hostname, None)
        for info in infos:
            ip = ipaddress.ip_address(info[4][0])
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved:
                return False
        return True
    except Exception:
        return False


def download_image_from_url(image_url, temp_dir, unique_id, max_bytes=10 * 1024 * 1024):
    """Downloads a remote image safely into temp_dir and returns its local file path."""
    # Handle Google Images redirect links (e.g. /imgres?imgurl=...)
    parsed = urllib.parse.urlparse(image_url)
    if 'google.' in (parsed.hostname or '') and parsed.path.startswith('/imgres'):
        qs = urllib.parse.parse_qs(parsed.query)
        if 'imgurl' in qs and qs['imgurl']:
            image_url = qs['imgurl'][0]

    if not is_safe_public_url(image_url):
        raise ValueError('URL de imagen no permitida o inválida.')

    req = urllib.request.Request(
        image_url,
        headers={
            'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36',
            'Accept': 'image/avif,image/webp,image/apng,image/*,*/*;q=0.8'
        }
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        chunks = []
        total = 0
        while True:
            chunk = resp.read(65536)
            if not chunk:
                break
            total += len(chunk)
            if total > max_bytes:
                raise ValueError('La imagen remota supera el límite de 10 MB.')
            chunks.append(chunk)
        raw_bytes = b''.join(chunks)

    if not raw_bytes:
        raise ValueError('No se recibieron datos de la imagen.')

    # Save raw bytes and verify Pillow can decode it
    out_path = os.path.join(temp_dir, f"{unique_id}_remote.img")
    with open(out_path, 'wb') as f:
        f.write(raw_bytes)
    try:
        with Image.open(out_path) as test_im:
            test_im.verify()
    except Exception:
        try:
            os.remove(out_path)
        except OSError:
            pass
        raise ValueError('El enlace arrastrado o pegado no apunta a una imagen válida.')
    return out_path


def preprocess_image(input_path, temp_dir, unique_id, max_dimension=1200,
                     colormode='color', sketch_cleanup=False, edge_sketch=False,
                     ink_threshold=165, contrast_boost=1.0, remove_white_bg=False,
                     smooth_photo=True, max_colors=None):
    """
    Normalizes orientation (EXIF), caps max dimension for fast serverless execution,
    applies gentle edge-preserving smoothing for clean vector shapes (eliminating
    photographic grain and specular white-hole artifacts), and optionally applies
    sketch cleanup for fashion & graphic line art.
    Returns (processed_path, preview_base64_url, width, height).
    """
    with Image.open(input_path) as raw_img:
        img = ImageOps.exif_transpose(raw_img)

        # Preserve alpha if PNG/WebP, otherwise RGB
        has_alpha = img.mode in ('RGBA', 'LA') or (img.mode == 'P' and 'transparency' in img.info)
        if has_alpha:
            img = img.convert('RGBA')
            white_bg = Image.new('RGBA', img.size, (255, 255, 255, 255))
            img = Image.alpha_composite(white_bg, img).convert('RGB')
        else:
            img = img.convert('RGB')

        # Resize proportionally if larger than max_dimension
        w, h = img.size
        if max(w, h) > max_dimension:
            scale = max_dimension / float(max(w, h))
            new_size = (max(1, int(w * scale)), max(1, int(h * scale)))
            img = img.resize(new_size, Image.Resampling.LANCZOS)
            w, h = img.size

        # Save a clean preview of the normalized original BEFORE filtering
        preview_path = os.path.join(temp_dir, f"{unique_id}_preview.jpg")
        img.save(preview_path, "JPEG", quality=88, optimize=True)
        with open(preview_path, "rb") as f:
            b64 = base64.b64encode(f.read()).decode('utf-8')
        preview_url = f"data:image/jpeg;base64,{b64}"
        try:
            os.remove(preview_path)
        except OSError:
            pass

        # Apply optional contrast boost
        if contrast_boost != 1.0:
            img = ImageEnhance.Contrast(img).enhance(contrast_boost)

        # Tech-Pack Line Art / Sketch extraction (works on real garment photos AND paper drawings)
        if edge_sketch:
            gray = ImageOps.grayscale(img)
            gray = gray.filter(ImageFilter.MedianFilter(size=3))
            gray = gray.filter(ImageFilter.GaussianBlur(radius=1.4))
            edges = gray.filter(ImageFilter.FIND_EDGES)
            blur = gray.filter(ImageFilter.GaussianBlur(radius=4.0))
            creases = ImageChops.subtract(blur, gray)
            combined = ImageChops.lighter(edges, creases)
            combined = ImageOps.autocontrast(combined, cutoff=1)
            inv = ImageOps.invert(combined)
            # Map ink_threshold (60..230) to line sensitivity (170..235)
            line_cutoff = clamp(int(145 + (ink_threshold * 0.35)), 165, 238)
            bw = inv.point(lambda p: 0 if p < line_cutoff else 255, mode='L')
            # Clear 3px border artifact from FIND_EDGES
            if bw.width > 10 and bw.height > 10:
                bw = ImageOps.expand(ImageOps.crop(bw, 3), border=3, fill=255)
            img = bw.convert('RGB')
        elif sketch_cleanup or colormode == 'binary':
            gray = ImageOps.grayscale(img)
            gray = ImageOps.autocontrast(gray, cutoff=2)
            if sketch_cleanup:
                thresh = clamp(int(ink_threshold), 40, 240)
                bw = gray.point(lambda p: 0 if p < thresh else 255, mode='L')
                img = bw.convert('RGB')
            else:
                img = gray.convert('RGB')
        elif smooth_photo:
            # Edge-preserving median filter removes leather/fabric/JPEG micro-noise
            img = img.filter(ImageFilter.MedianFilter(size=3))
            # Clean color quantization keeps vector shapes cohesive and solid
            if max_colors and 2 <= max_colors <= 64:
                img = img.quantize(
                    colors=max_colors,
                    method=Image.Quantize.MEDIANCUT,
                    dither=Image.Dither.NONE
                ).convert('RGB')
        elif max_colors and 2 <= max_colors <= 64 and colormode == 'color':
            img = img.quantize(
                colors=max_colors,
                method=Image.Quantize.MEDIANCUT,
                dither=Image.Dither.NONE
            ).convert('RGB')

        # Save lossless PNG for vtracer input
        processed_path = os.path.join(temp_dir, f"{unique_id}_proc.png")
        img.save(processed_path, "PNG")
        return processed_path, preview_url, w, h


def is_near_white(hex_color, threshold=242):
    """Returns True if a #RRGGBB hex color is near pure white."""
    c = hex_color.lstrip('#').lower()
    if len(c) == 3:
        c = ''.join(ch * 2 for ch in c)
    if len(c) != 6:
        return False
    try:
        r = int(c[0:2], 16)
        g = int(c[2:4], 16)
        b = int(c[4:6], 16)
        return r >= threshold and g >= threshold and b >= threshold
    except ValueError:
        return False


def postprocess_svg(svg_content, width, height, remove_white_bg=False):
    """
    Ensures proper viewBox, extracts palette & telemetry stats,
    and optionally strips near-white paper background paths.
    """
    # 1. Ensure viewBox exists on the root <svg> tag
    svg_tag_match = re.search(r'<svg\b[^>]*>', svg_content, flags=re.IGNORECASE)
    if svg_tag_match:
        svg_tag = svg_tag_match.group(0)
        if 'viewBox=' not in svg_tag and 'viewbox=' not in svg_tag:
            w_m = re.search(r'width="([\d.]+)"', svg_tag)
            h_m = re.search(r'height="([\d.]+)"', svg_tag)
            vw = w_m.group(1) if w_m else str(width)
            vh = h_m.group(1) if h_m else str(height)
            new_svg_tag = svg_tag[:-1] + f' viewBox="0 0 {vw} {vh}">'
            svg_content = svg_content[:svg_tag_match.start()] + new_svg_tag + svg_content[svg_tag_match.end():]

    # 2. Optionally remove near-white background paths
    if remove_white_bg:
        def strip_white_path(match):
            path_tag = match.group(0)
            fill_match = re.search(r'fill="(#[0-9a-fA-F]{3,6}|white|rgb\([^)]+\))"', path_tag)
            if fill_match:
                fill_val = fill_match.group(1).lower()
                if fill_val == 'white' or (fill_val.startswith('#') and is_near_white(fill_val, threshold=242)):
                    return ''
            return path_tag

        svg_content = re.sub(r'<path\b[^>]*/>', strip_white_path, svg_content)
        # Clean extra blank lines
        svg_content = re.sub(r'\n\s*\n+', '\n', svg_content)

    # 3. Extract vector telemetry (path count, color palette)
    paths = re.findall(r'<path\b[^>]*>', svg_content)
    fills = re.findall(r'fill="(#[0-9a-fA-F]{6})"', svg_content)
    normalized_fills = [c.upper() for c in fills]
    color_counts = Counter(normalized_fills)
    palette = [color for color, _ in color_counts.most_common(10)]

    stats = {
        'paths': len(paths),
        'colors': len(color_counts),
        'palette': palette,
        'size_kb': round(len(svg_content.encode('utf-8')) / 1024.0, 1),
        'width': width,
        'height': height
    }
    return svg_content, stats


def run_vtracer(processing_path, output_path, colormode, hierarchical, mode,
                filter_speckle, color_precision, layer_difference,
                corner_threshold, length_threshold, max_iterations,
                splice_threshold, path_precision, max_colors=None, simplify=None):
    """Compatible wrapper for both vtracer >= 1.0 (Config API) and vtracer 0.6.x."""
    if hasattr(vtracer, 'Config'):
        v1_mode = 'pixel' if mode == 'none' else mode
        v1_clustering = 'bw' if colormode == 'binary' else 'color-cluster'
        cfg_kwargs = dict(
            clustering=v1_clustering,
            hierarchical=hierarchical,
            mode=v1_mode,
            filter_speckle=filter_speckle,
            color_precision=color_precision,
            layer_difference=layer_difference,
            corner_threshold=corner_threshold,
            length_threshold=length_threshold,
            max_iterations=max_iterations,
            splice_threshold=splice_threshold,
            path_precision=path_precision,
            optimize=1
        )
        if colormode == 'color' and max_colors and max_colors > 0:
            cfg_kwargs['max_colors'] = max_colors
        if simplify and simplify > 0:
            cfg_kwargs['simplify'] = simplify
        cfg = vtracer.Config(**cfg_kwargs)
        cfg.convert_file(processing_path, output_path)
    else:
        vtracer.convert_image_to_svg_py(
            processing_path,
            output_path,
            colormode=colormode,
            hierarchical=hierarchical,
            mode=mode,
            filter_speckle=filter_speckle,
            color_precision=color_precision,
            layer_difference=layer_difference,
            corner_threshold=corner_threshold,
            length_threshold=length_threshold,
            max_iterations=max_iterations,
            splice_threshold=splice_threshold,
            path_precision=path_precision
        )


@app.route('/')
def index():
    return render_template('index.html')


@app.route('/favicon.ico')
def favicon():
    svg_icon = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
        '<rect width="64" height="64" rx="16" fill="#1D1D1F"/>'
        '<path d="M18 44 C18 24, 46 24, 46 44" stroke="#FFFFFF" stroke-width="4" fill="none" stroke-linecap="round"/>'
        '<circle cx="18" cy="44" r="4.5" fill="#0071E3"/>'
        '<circle cx="46" cy="44" r="4.5" fill="#0071E3"/>'
        '<circle cx="32" cy="20" r="4" fill="#FFFFFF"/>'
        '<line x1="18" y1="20" x2="46" y2="20" stroke="#86868B" stroke-width="2" stroke-dasharray="3 3"/>'
        '</svg>'
    )
    return Response(svg_icon, mimetype='image/svg+xml')


@app.route('/api/health')
def health():
    return jsonify({
        'status': 'ok',
        'heif_supported': HEIF_SUPPORTED,
        'engine': 'vtracer'
    })


@app.route('/vectorize', methods=['POST'])
def vectorize():
    image_url = (request.form.get('image_url') or '').strip()
    has_file = 'file' in request.files and bool(request.files['file'].filename)

    if not has_file and not image_url:
        return jsonify({'error': 'No se recibió ningún archivo ni enlace de imagen.'}), 400

    ext = ''
    if has_file:
        file = request.files['file']
        ext = os.path.splitext(file.filename)[1].lower()
        if ext in ('.heic', '.heif') and not HEIF_SUPPORTED:
            return jsonify({'error': 'El soporte HEIC no está disponible en este servidor. Convierte la imagen a JPG o PNG.'}), 400

    # Parse and sanitize parameters
    colormode = request.form.get('colormode', 'color')
    if colormode not in ('color', 'binary'):
        colormode = 'color'

    hierarchical = request.form.get('hierarchical', 'stacked')
    if hierarchical not in ('stacked', 'cutout'):
        hierarchical = 'stacked'

    mode = request.form.get('mode', 'spline')
    if mode not in ('spline', 'polygon', 'none'):
        mode = 'spline'

    filter_speckle = clamp(int(request.form.get('filter_speckle', 6)), 0, 32)
    color_precision = clamp(int(request.form.get('color_precision', 6)), 1, 8)
    layer_difference = clamp(int(request.form.get('layer_difference', 24)), 1, 64)
    corner_threshold = clamp(int(request.form.get('corner_threshold', 60)), 10, 120)
    length_threshold = clamp(float(request.form.get('length_threshold', 4.0)), 1.0, 15.0)
    max_iterations = clamp(int(request.form.get('max_iterations', 10)), 1, 20)
    splice_threshold = clamp(int(request.form.get('splice_threshold', 45)), 10, 120)
    path_precision = clamp(int(request.form.get('path_precision', 2)), 1, 8)
    max_dimension = clamp(int(request.form.get('max_dimension', 1200)), 512, 2000)

    raw_max_colors = int(request.form.get('max_colors', 24))
    max_colors = clamp(raw_max_colors, 2, 64) if raw_max_colors > 0 else None

    raw_simplify = float(request.form.get('simplify', 1.2))
    simplify = clamp(raw_simplify, 0.0, 4.0) if raw_simplify > 0 else None

    remove_white_bg = request.form.get('remove_white_bg', 'false').lower() == 'true'
    sketch_cleanup = request.form.get('sketch_cleanup', 'false').lower() == 'true'
    edge_sketch = request.form.get('edge_sketch', 'false').lower() == 'true'
    smooth_photo = request.form.get('smooth_photo', 'true').lower() == 'true'
    ink_threshold = clamp(int(request.form.get('ink_threshold', 165)), 40, 240)
    contrast_boost = clamp(float(request.form.get('contrast_boost', 1.0)), 0.5, 2.5)

    temp_dir = tempfile.gettempdir()
    unique_id = str(uuid.uuid4())
    input_path = None
    processed_path = None
    output_path = os.path.join(temp_dir, f"{unique_id}.svg")

    try:
        if has_file:
            safe_ext = ext if (ext and len(ext) <= 8 and ext.startswith('.')) else '.img'
            input_path = os.path.join(temp_dir, f"{unique_id}{safe_ext}")
            file.save(input_path)
            try:
                with Image.open(input_path) as test_im:
                    test_im.verify()
            except Exception:
                return jsonify({'error': 'El archivo subido no es una imagen válida o el formato no es compatible.'}), 400
        else:
            input_path = download_image_from_url(image_url, temp_dir, unique_id)

        processed_path, preview_url, w, h = preprocess_image(
            input_path=input_path,
            temp_dir=temp_dir,
            unique_id=unique_id,
            max_dimension=max_dimension,
            colormode=colormode,
            sketch_cleanup=sketch_cleanup,
            edge_sketch=edge_sketch,
            ink_threshold=ink_threshold,
            contrast_boost=contrast_boost,
            remove_white_bg=remove_white_bg,
            smooth_photo=smooth_photo,
            max_colors=max_colors
        )

        run_vtracer(
            processing_path=processed_path,
            output_path=output_path,
            colormode=colormode,
            hierarchical=hierarchical,
            mode=mode,
            filter_speckle=filter_speckle,
            color_precision=color_precision,
            layer_difference=layer_difference,
            corner_threshold=corner_threshold,
            length_threshold=length_threshold,
            max_iterations=max_iterations,
            splice_threshold=splice_threshold,
            path_precision=path_precision,
            max_colors=max_colors,
            simplify=simplify
        )

        with open(output_path, 'r', encoding='utf-8') as svg_file:
            svg_content = svg_file.read()

        svg_content, stats = postprocess_svg(
            svg_content, w, h, remove_white_bg=remove_white_bg
        )

        return jsonify({
            'success': True,
            'svg': svg_content,
            'original_url': preview_url,
            'stats': stats
        })

    except Exception as e:
        return jsonify({'error': f'Error al vectorizar la imagen: {str(e)}'}), 500
    finally:
        for p in (input_path, processed_path, output_path):
            if p and os.path.exists(p):
                try:
                    os.remove(p)
                except OSError:
                    pass


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5001, debug=False)
