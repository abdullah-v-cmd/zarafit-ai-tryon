import os
import io
import base64
import uuid
import json
import asyncio
import logging
import httpx
from pathlib import Path
from typing import Optional, List
import requests
from PIL import Image, ImageFilter, ImageEnhance, ImageDraw
import numpy as np
import cv2

from fastapi import FastAPI, File, UploadFile, HTTPException, Form
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, JSONResponse, FileResponse
from fastapi.middleware.cors import CORSMiddleware
import uvicorn

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title="ZaraFit - AI Virtual Try-On", version="2.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount static files
app.mount("/static", StaticFiles(directory="static"), name="static")
app.mount("/uploads", StaticFiles(directory="uploads"), name="uploads")

UPLOAD_DIR = Path("uploads")
UPLOAD_DIR.mkdir(exist_ok=True)

# ──────────────────────────────────────────────
#  SAMPLE CLOTHING CATALOG (public free images)
# ──────────────────────────────────────────────
CLOTHING_CATALOG = [
    {
        "id": "c1",
        "name": "Classic White Shirt",
        "category": "tops",
        "color": "White",
        "brand": "Zara",
        "price": "$49.99",
        "image": "https://images.unsplash.com/photo-1596755094514-f87e34085b2c?w=400&q=80",
        "tags": ["casual", "formal", "white"]
    },
    {
        "id": "c2",
        "name": "Black T-Shirt",
        "category": "tops",
        "color": "Black",
        "brand": "H&M",
        "price": "$19.99",
        "image": "https://images.unsplash.com/photo-1521572163474-6864f9cf17ab?w=400&q=80",
        "tags": ["casual", "black", "basic"]
    },
    {
        "id": "c3",
        "name": "Floral Summer Dress",
        "category": "dresses",
        "color": "Multicolor",
        "brand": "Mango",
        "price": "$79.99",
        "image": "https://images.unsplash.com/photo-1572804013309-59a88b7e92f1?w=400&q=80",
        "tags": ["casual", "summer", "floral"]
    },
    {
        "id": "c4",
        "name": "Navy Blue Blazer",
        "category": "outerwear",
        "color": "Navy",
        "brand": "Zara",
        "price": "$129.99",
        "image": "https://images.unsplash.com/photo-1507679799987-c73779587ccf?w=400&q=80",
        "tags": ["formal", "navy", "blazer"]
    },
    {
        "id": "c5",
        "name": "Red Evening Gown",
        "category": "dresses",
        "color": "Red",
        "brand": "Gucci",
        "price": "$299.99",
        "image": "https://images.unsplash.com/photo-1566174053879-31528523f8ae?w=400&q=80",
        "tags": ["formal", "red", "gown"]
    },
    {
        "id": "c6",
        "name": "Denim Jacket",
        "category": "outerwear",
        "color": "Blue",
        "brand": "Levi's",
        "price": "$89.99",
        "image": "https://images.unsplash.com/photo-1544441893-675973e31985?w=400&q=80",
        "tags": ["casual", "denim", "blue"]
    },
    {
        "id": "c7",
        "name": "Striped Polo Shirt",
        "category": "tops",
        "color": "Blue/White",
        "brand": "Ralph Lauren",
        "price": "$69.99",
        "image": "https://images.unsplash.com/photo-1586790170083-2f9ceadc732d?w=400&q=80",
        "tags": ["casual", "polo", "striped"]
    },
    {
        "id": "c8",
        "name": "Floral Maxi Dress",
        "category": "dresses",
        "color": "Pink",
        "brand": "Zara",
        "price": "$99.99",
        "image": "https://images.unsplash.com/photo-1515372039744-b8f02a3ae446?w=400&q=80",
        "tags": ["casual", "maxi", "pink"]
    },
    {
        "id": "c9",
        "name": "Business Suit",
        "category": "suits",
        "color": "Charcoal",
        "brand": "Hugo Boss",
        "price": "$399.99",
        "image": "https://images.unsplash.com/photo-1594938298603-c8148c4b4ca7?w=400&q=80",
        "tags": ["formal", "suit", "business"]
    },
    {
        "id": "c10",
        "name": "Casual Hoodie",
        "category": "tops",
        "color": "Gray",
        "brand": "Nike",
        "price": "$59.99",
        "image": "https://images.unsplash.com/photo-1556821840-3a63f15732ce?w=400&q=80",
        "tags": ["casual", "hoodie", "gray"]
    },
    {
        "id": "c11",
        "name": "White Wedding Dress",
        "category": "dresses",
        "color": "White",
        "brand": "Vera Wang",
        "price": "$599.99",
        "image": "https://images.unsplash.com/photo-1594552072238-b8a33785b6cd?w=400&q=80",
        "tags": ["formal", "wedding", "white"]
    },
    {
        "id": "c12",
        "name": "Leather Jacket",
        "category": "outerwear",
        "color": "Black",
        "brand": "AllSaints",
        "price": "$199.99",
        "image": "https://images.unsplash.com/photo-1551028719-00167b16eac5?w=400&q=80",
        "tags": ["casual", "leather", "black"]
    }
]


# ──────────────────────────────────────────────
#  ADVANCED VIRTUAL TRY-ON ENGINE
# ──────────────────────────────────────────────

def pil_to_base64(img: Image.Image, fmt="PNG") -> str:
    buf = io.BytesIO()
    img.save(buf, format=fmt)
    return base64.b64encode(buf.getvalue()).decode()


def base64_to_pil(b64_str: str) -> Image.Image:
    data = base64.b64decode(b64_str)
    return Image.open(io.BytesIO(data)).convert("RGBA")


def load_image_from_bytes(data: bytes) -> Image.Image:
    return Image.open(io.BytesIO(data)).convert("RGBA")


def load_image_from_url(url: str) -> Optional[Image.Image]:
    try:
        resp = requests.get(url, timeout=10, headers={"User-Agent": "Mozilla/5.0"})
        resp.raise_for_status()
        return Image.open(io.BytesIO(resp.content)).convert("RGBA")
    except Exception as e:
        logger.warning(f"Failed to load image from URL {url}: {e}")
        return None


def remove_background(img: Image.Image) -> Image.Image:
    """Remove background using rembg."""
    try:
        from rembg import remove
        rgb_img = img.convert("RGB")
        buf_in = io.BytesIO()
        rgb_img.save(buf_in, format="PNG")
        buf_in.seek(0)
        out_data = remove(buf_in.read())
        result = Image.open(io.BytesIO(out_data)).convert("RGBA")
        return result
    except Exception as e:
        logger.warning(f"rembg failed: {e}, using fallback")
        return img.convert("RGBA")


def detect_body_region(img: Image.Image):
    """Detect upper-body bounding box using OpenCV face+body detection."""
    try:
        img_rgb = np.array(img.convert("RGB"))
        img_bgr = cv2.cvtColor(img_rgb, cv2.COLOR_RGB2BGR)
        gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)

        face_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
        faces = face_cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=4, minSize=(30, 30))

        W, H = img.size
        if len(faces) > 0:
            fx, fy, fw, fh = faces[0]
            # Upper body: from face top down to ~60% of image
            body_top = max(0, fy + fh)
            body_bottom = min(H, fy + fh + int(H * 0.55))
            body_left = max(0, fx - fw)
            body_right = min(W, fx + 2 * fw)
            return (body_left, body_top, body_right, body_bottom)
        else:
            # Fallback: assume upper-body occupies middle horizontal strip
            return (int(W * 0.1), int(H * 0.15), int(W * 0.9), int(H * 0.70))
    except Exception as e:
        logger.warning(f"Body detection error: {e}")
        W, H = img.size
        return (int(W * 0.1), int(H * 0.15), int(W * 0.9), int(H * 0.70))


def advanced_tryon(person_img: Image.Image, cloth_img: Image.Image) -> Image.Image:
    """
    Advanced virtual try-on pipeline:
    1. Remove cloth background
    2. Detect body region on person image
    3. Warp + blend cloth onto detected region
    4. Apply realistic lighting/shadow
    """
    person = person_img.convert("RGBA")
    W, H = person.size

    # Step 1: Remove background from clothing
    cloth_nobg = remove_background(cloth_img)

    # Step 2: Detect body bounding box
    bx1, by1, bx2, by2 = detect_body_region(person)
    bw = bx2 - bx1
    bh = by2 - by1

    # Step 3: Resize cloth to fit the body region
    cloth_w = int(bw * 1.05)
    cloth_h = int(bh * 1.10)
    cloth_resized = cloth_nobg.resize((cloth_w, cloth_h), Image.LANCZOS)

    # Step 4: Create a composite layer
    composite = person.copy()

    # Slight shadow / depth effect under cloth
    shadow = Image.new("RGBA", (cloth_w + 20, cloth_h + 20), (0, 0, 0, 0))
    shadow_draw = ImageDraw.Draw(shadow)
    shadow_draw.rectangle([10, 10, cloth_w + 10, cloth_h + 10], fill=(0, 0, 0, 60))
    shadow = shadow.filter(ImageFilter.GaussianBlur(8))
    sx = bx1 - 5
    sy = by1 - 5
    if sx >= 0 and sy >= 0:
        composite.paste(shadow, (sx, sy), shadow)

    # Step 5: Blend clothing with slight transparency for realism
    # Extract alpha from cloth
    cloth_arr = np.array(cloth_resized).astype(np.float32)
    alpha_mask = cloth_arr[:, :, 3:4] / 255.0

    # Colour-correct cloth to match person's lighting
    person_patch = np.array(composite.crop((bx1, by1, bx2, by2))).astype(np.float32)
    if person_patch.shape[:2] == (cloth_h, cloth_w):
        # Simple luminance matching
        p_lum = np.mean(person_patch[:, :, :3])
        c_lum = np.mean(cloth_arr[:, :, :3] * alpha_mask)
        if c_lum > 0:
            correction = np.clip(p_lum / c_lum, 0.7, 1.3)
            cloth_arr[:, :, :3] = np.clip(cloth_arr[:, :, :3] * correction, 0, 255)

    cloth_corrected = Image.fromarray(cloth_arr.astype(np.uint8), "RGBA")

    # Step 6: Paste cloth onto composite
    paste_x = bx1 - int((cloth_w - bw) / 2)
    paste_y = by1 - int(bh * 0.02)
    composite.paste(cloth_corrected, (paste_x, paste_y), cloth_corrected)

    # Step 7: Soft edge blending
    composite = composite.filter(ImageFilter.SMOOTH)

    return composite.convert("RGB")


def try_on_via_gradio(person_img: Image.Image, cloth_img: Image.Image) -> Optional[Image.Image]:
    """Try to use HuggingFace Gradio space for IDM-VTON."""
    try:
        from gradio_client import Client, handle_file
        import tempfile

        client = Client("yisol/IDM-VTON", hf_token=None)

        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as f1:
            person_img.convert("RGB").save(f1.name, "JPEG")
            p_path = f1.name
        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as f2:
            cloth_img.convert("RGB").save(f2.name, "JPEG")
            c_path = f2.name

        result = client.predict(
            dict={"background": handle_file(p_path), "layers": [], "composite": None},
            garm_img=handle_file(c_path),
            garment_des="virtual try-on",
            is_checked=True,
            is_checked_crop=False,
            denoise_steps=30,
            seed=42,
            api_name="/tryon"
        )
        if result and isinstance(result, (list, tuple)) and result[0]:
            out_img = Image.open(result[0]).convert("RGB")
            os.unlink(p_path)
            os.unlink(c_path)
            return out_img
    except Exception as e:
        logger.warning(f"Gradio IDM-VTON failed: {e}")
    return None


async def process_tryon(person_bytes: bytes, cloth_bytes: Optional[bytes], cloth_url: Optional[str]) -> Image.Image:
    """Main try-on orchestrator."""
    person_img = load_image_from_bytes(person_bytes)

    if cloth_bytes:
        cloth_img = load_image_from_bytes(cloth_bytes)
    elif cloth_url:
        cloth_img = load_image_from_url(cloth_url)
        if cloth_img is None:
            raise HTTPException(400, "Could not load clothing image from URL")
    else:
        raise HTTPException(400, "No clothing image provided")

    # Try IDM-VTON via Gradio first (best quality)
    result = await asyncio.to_thread(try_on_via_gradio, person_img, cloth_img)

    if result is None:
        # Fallback: our own advanced pipeline
        result = await asyncio.to_thread(advanced_tryon, person_img, cloth_img)

    return result


# ──────────────────────────────────────────────
#  API ENDPOINTS
# ──────────────────────────────────────────────

@app.get("/", response_class=HTMLResponse)
async def root():
    with open("templates/index.html", "r") as f:
        return f.read()


@app.get("/api/catalog")
async def get_catalog(category: Optional[str] = None, search: Optional[str] = None):
    items = CLOTHING_CATALOG
    if category and category != "all":
        items = [i for i in items if i["category"] == category]
    if search:
        s = search.lower()
        items = [i for i in items if
                 s in i["name"].lower() or s in i["color"].lower() or
                 s in i["brand"].lower() or any(s in t for t in i["tags"])]
    return {"items": items, "total": len(items)}


@app.post("/api/tryon")
async def virtual_tryon(
    person_image: UploadFile = File(...),
    cloth_image: Optional[UploadFile] = File(None),
    cloth_url: Optional[str] = Form(None),
    cloth_id: Optional[str] = Form(None),
):
    """Main virtual try-on endpoint."""
    try:
        person_bytes = await person_image.read()

        cloth_bytes = None
        resolved_url = cloth_url

        if cloth_image and cloth_image.filename:
            cloth_bytes = await cloth_image.read()
        elif cloth_id:
            item = next((i for i in CLOTHING_CATALOG if i["id"] == cloth_id), None)
            if item:
                resolved_url = item["image"]

        result_img = await process_tryon(person_bytes, cloth_bytes, resolved_url)

        # Save result
        result_id = str(uuid.uuid4())[:8]
        result_path = UPLOAD_DIR / f"result_{result_id}.jpg"
        result_img.save(str(result_path), "JPEG", quality=92)

        b64 = pil_to_base64(result_img, "JPEG")
        return JSONResponse({
            "success": True,
            "result_image": f"data:image/jpeg;base64,{b64}",
            "result_url": f"/uploads/result_{result_id}.jpg",
            "result_id": result_id
        })

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Try-on error: {e}", exc_info=True)
        raise HTTPException(500, f"Try-on processing failed: {str(e)}")


@app.post("/api/upload-person")
async def upload_person(image: UploadFile = File(...)):
    """Upload and validate a person image."""
    try:
        data = await image.read()
        img = Image.open(io.BytesIO(data))
        img.verify()
        img = Image.open(io.BytesIO(data)).convert("RGB")

        img_id = str(uuid.uuid4())[:8]
        save_path = UPLOAD_DIR / f"person_{img_id}.jpg"
        img.save(str(save_path), "JPEG", quality=92)

        thumb = img.copy()
        thumb.thumbnail((300, 400))
        thumb_b64 = pil_to_base64(thumb, "JPEG")

        return JSONResponse({
            "success": True,
            "image_id": img_id,
            "image_url": f"/uploads/person_{img_id}.jpg",
            "thumbnail": f"data:image/jpeg;base64,{thumb_b64}",
            "width": img.width,
            "height": img.height
        })
    except Exception as e:
        raise HTTPException(400, f"Invalid image: {str(e)}")


@app.post("/api/upload-cloth")
async def upload_cloth(image: UploadFile = File(...), name: str = Form("Custom Cloth")):
    """Upload a custom clothing item."""
    try:
        data = await image.read()
        img = Image.open(io.BytesIO(data)).convert("RGB")

        cloth_id = str(uuid.uuid4())[:8]
        save_path = UPLOAD_DIR / f"cloth_{cloth_id}.jpg"
        img.save(str(save_path), "JPEG", quality=92)

        thumb = img.copy()
        thumb.thumbnail((300, 400))
        thumb_b64 = pil_to_base64(thumb, "JPEG")

        return JSONResponse({
            "success": True,
            "cloth_id": cloth_id,
            "cloth_url": f"/uploads/cloth_{cloth_id}.jpg",
            "thumbnail": f"data:image/jpeg;base64,{thumb_b64}",
            "name": name
        })
    except Exception as e:
        raise HTTPException(400, f"Invalid image: {str(e)}")


@app.get("/api/health")
async def health():
    return {"status": "ok", "service": "ZaraFit AI Try-On v2.0"}


if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=3000, reload=False)
