from fastapi import FastAPI, Request, Header, HTTPException
from fastapi.responses import JSONResponse, FileResponse
from PIL import Image
import base64
import uvicorn

app = FastAPI()

# Temporary storage for chunked uploads
upload_sessions = {}

server = None
isOnline = False

addr = "http://127.0.0.1:8000"

@app.post("/upload_chunk")
async def upload_chunk(
    request: Request,
    x_session: str = Header(None),
    x_width: int = Header(0),
    x_height: int = Header(0),
    x_index: int = Header(-1),
    x_total: int = Header(-1),
    x_encoded: str = Header("raw")
):
    """
    Accepts chunked RGBA data.
    Headers required:
      X-Session: unique session id (string)
      X-Width: image width
      X-Height: image height
      X-Index: current chunk index (0-based)
      X-Total: total number of chunks
      X-Encoded: "base64" or "raw"
    Body is chunk data (raw bytes or base64 string).
    """

    session_id = x_session
    width = x_width
    height = x_height
    index = x_index
    total = x_total
    encoded = x_encoded.lower()

    if not session_id or width <= 0 or height <= 0 or index < 0 or total <= 0:
        raise HTTPException(status_code=400, detail="Missing or invalid headers")

    raw_bytes = await request.body()
    if encoded == "base64":
        raw_bytes = base64.b64decode(raw_bytes)

    # Store chunk
    if session_id not in upload_sessions:
        upload_sessions[session_id] = {
            "width": width,
            "height": height,
            "chunks": [None] * total
        }
    upload_sessions[session_id]["chunks"][index] = raw_bytes

    # If all chunks received, assemble
    if all(upload_sessions[session_id]["chunks"]):
        full_bytes = b"".join(upload_sessions[session_id]["chunks"])
        expected = width * height * 4
        if len(full_bytes) != expected:
            raise HTTPException(
                status_code=400,
                detail=f"Expected {expected} bytes, got {len(full_bytes)}"
            )

        img = Image.frombuffer("RGBA", (width, height), full_bytes, "raw", "RGBA", 0, 1)
        out_name = f"{session_id}.png"
        img.save(out_name)

        # Cleanup
        del upload_sessions[session_id]

        return JSONResponse({"status": "ok", "message": f"Image saved as {out_name}"})

    return JSONResponse({"status": "partial", "message": f"Chunk {index+1}/{total} received"})

@app.post("/end")
async def end():
    if server is None:
        return JSONResponse({"status": "error", "message": "Server not running"}, status_code=400)
    
    server.should_exit = True
    return {"status": "ok", "message": "Server shutting down"}

@app.post("/")
async def main():
    return "Ok"

def online():
    global server
    global isOnline
    config = uvicorn.Config(app, host="127.0.0.1", port=8000)
    server = uvicorn.Server(config)
    isOnline = True
    server.run()

    