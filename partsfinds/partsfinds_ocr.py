# partsfinds_ocr.py
import os
import re
import io
import uuid
import logging
from typing import Tuple, List, Dict
from PIL import Image, ImageOps
import cv2
import numpy as np
import pytesseract
import requests

logger = logging.getLogger(__name__)

# Si Tesseract no está en PATH en Windows, descomenta y ajusta:
# pytesseract.pytesseract.tesseract_cmd = r"C:\Program Files\Tesseract-OCR\tesseract.exe"

def download_image(session: requests.Session, url: str, out_dir: str) -> str:
    """Descarga imagen respetando cookies/session; devuelve path local."""
    os.makedirs(out_dir, exist_ok=True)
    fname = f"{uuid.uuid4().hex}_{os.path.basename(url).split('?')[0]}"
    path = os.path.join(out_dir, fname)
    headers = {"User-Agent": "Mozilla/5.0 (compatible)"}
    r = session.get(url, headers=headers, timeout=30, stream=True)
    r.raise_for_status()
    with open(path, "wb") as f:
        for chunk in r.iter_content(1024):
            f.write(chunk)
    return path

def preprocess_image_for_ocr(path: str) -> Image.Image:
    """Carga la imagen con PIL/OpenCV, la deskewa/binariza y devuelve PIL Image lista para OCR."""
    # Cargar con OpenCV para operaciones
    img_cv = cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_COLOR)
    if img_cv is None:
        raise ValueError("No se pudo leer la imagen: " + path)

    # Convertir a gris
    gray = cv2.cvtColor(img_cv, cv2.COLOR_BGR2GRAY)

    # Resize si muy pequeña (mejora OCR)
    h, w = gray.shape
    target_h = 800
    if h < target_h:
        scale = target_h / h
        gray = cv2.resize(gray, (int(w * scale), target_h), interpolation=cv2.INTER_LINEAR)

    # Aplicar filtro bilateral o blur si hay ruido
    gray = cv2.bilateralFilter(gray, 9, 75, 75)

    # Binarizar adaptativo
    th = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                               cv2.THRESH_BINARY, 31, 10)

    # Deskew (rotación leve)
    coords = np.column_stack(np.where(th > 0))
    if coords.size:
        angle = cv2.minAreaRect(coords)[-1]
        if angle < -45:
            angle = -(90 + angle)
        else:
            angle = -angle
        if abs(angle) > 0.1:
            (h, w) = th.shape
            M = cv2.getRotationMatrix2D((w // 2, h // 2), angle, 1.0)
            th = cv2.warpAffine(th, M, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)

    # Convertir a PIL Image y aumentar contraste
    pil_img = Image.fromarray(th)
    pil_img = ImageOps.autocontrast(pil_img)
    return pil_img

def ocr_image_get_text_and_conf(pil_img: Image.Image, lang: str = "eng+spa") -> Tuple[str, float]:
    """
    Ejecuta Tesseract y retorna (texto_plano, mean_confidence_0_100).
    Usa image_to_data para obtener confidence por palabra.
    """
    # Configuración de Tesseract: psm 6 (assume a block of text / table)
    custom_oem_psm_config = r"--oem 3 --psm 6"
    data = pytesseract.image_to_data(pil_img, lang=lang, config=custom_oem_psm_config, output_type=pytesseract.Output.DICT)

    words = []
    confs = []
    n_boxes = len(data['level'])
    for i in range(n_boxes):
        text = data['text'][i].strip()
        conf = int(data['conf'][i]) if data['conf'][i].lstrip('-').isdigit() else -1
        if text:
            words.append(text)
            if conf >= 0:
                confs.append(conf)

    mean_conf = float(np.mean(confs)) if confs else 0.0
    full_text = "\n".join([
        # Reconstruir por líneas (pytesseract da el 'line_num' y 'par_num' si necesitas)
        line for line in pytesseract.image_to_string(pil_img, lang=lang, config=custom_oem_psm_config).splitlines()
        if line.strip()
    ])
    return full_text, mean_conf  # mean_conf en escala 0-100

# Heurística simple para parsear tablas OCR a rows estructurados
YEAR_RE = re.compile(r"\b(19|20)\d{2}\b")
YEAR_RANGE_RE = re.compile(r"\b(19|20)\d{2}\s*[-–]\s*(19|20)\d{2}\b")

def parse_ocr_table(text: str, default_manufacturer: str = None, product_part_input: str = None) -> List[Dict]:
    """
    Devuelve lista de dicts: manufacturer, model, year_from, year_to, raw_text_row.
    Entradas: texto plano del OCR.
    Heurística: cada línea del OCR se considera una fila; extrae rango de años y resto es modelo.
    """
    rows = []
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    for ln in lines:
        # Normalizar múltiples separadores en una sola barra
        ln_norm = re.sub(r"\s{2,}", " ", ln)
        # Buscar rango de año primero
        yr_from = yr_to = None
        m_range = YEAR_RANGE_RE.search(ln_norm)
        if m_range:
            parts = re.findall(r"(19|20)\d{2}", m_range.group(0))
            if len(parts) >= 2:
                yr_from = int(parts[0])
                yr_to = int(parts[1])
            # remover parte del string
            ln_norm = ln_norm.replace(m_range.group(0), "").strip(" -–,:")
        else:
            # buscar único año
            m_single = YEAR_RE.search(ln_norm)
            if m_single:
                yr_from = int(m_single.group(0))
                yr_to = yr_from
                ln_norm = ln_norm.replace(m_single.group(0), "").strip(" -–,:")
        # Intentar separar manufacturer/model si hay un separador tipo " - " o ":"
        manufacturer = default_manufacturer
        model = ln_norm
        # Si la línea tiene una coma o guion que separa fabricante y modelo
        if " - " in ln_norm:
            parts = ln_norm.split(" - ", 1)
            manufacturer = manufacturer or parts[0].strip()
            model = parts[1].strip()
        elif ":" in ln_norm and len(ln_norm.split(":", 1)[0]) <= 20:
            parts = ln_norm.split(":", 1)
            manufacturer = manufacturer or parts[0].strip()
            model = parts[1].strip()
        # Fallbacks
        model = model.strip()
        if not model:
            model = None

        rows.append({
            "manufacturer": manufacturer,
            "model": model,
            "year_from": yr_from,
            "year_to": yr_to,
            "raw_compatibility_text": ln,
            "fitment_confidence": None,  # rellenaremos en el caller si queremos
            "part_number_input": product_part_input,
        })
    return rows

# Función de alto nivel
def extract_compat_from_image_url(session: requests.Session,
                                  image_url: str,
                                  out_image_dir: str,
                                  default_manufacturer: str = None,
                                  part_number_input: str = None,
                                  conf_threshold: float = 45.0) -> Tuple[List[Dict], Dict]:
    """
    Descarga imagen, OCR, y retorna (rows_parsed, meta).
    Si confidence < conf_threshold guarda la imagen y devuelve rows_parsed=[] y meta['needs_ocr']=True.
    meta contiene: image_path, mean_conf, needs_ocr.
    """
    meta = {"image_url": image_url, "image_path": None, "mean_conf": 0.0, "needs_ocr": False}
    try:
        img_path = download_image(session, image_url, out_image_dir)
        meta["image_path"] = img_path
        pil_img = preprocess_image_for_ocr(img_path)
        text, mean_conf = ocr_image_get_text_and_conf(pil_img)
        meta["mean_conf"] = mean_conf
        if mean_conf < conf_threshold:
            meta["needs_ocr"] = True
            logger.info(f"OCR low confidence ({mean_conf:.1f}) for {image_url} -> saved for manual review: {img_path}")
            return [], meta
        rows = parse_ocr_table(text, default_manufacturer=default_manufacturer, product_part_input=part_number_input)
        # Set fitment_confidence as mean_conf for now
        for r in rows:
            r["fitment_confidence"] = round(mean_conf / 100.0, 2)  # 0.0-1.0
        return rows, meta
    except Exception as e:
        logger.exception("Error procesando imagen OCR: %s", e)
        meta["needs_ocr"] = True
        return [], meta