import { useEffect, useState } from "react";
import { Box, CircularProgress, Typography } from "@mui/material";
import axios from "axios";

const API = "http://127.0.0.1:5000";

function ProtectedImage({ relativePath, alt = "Document image", sx = {}, zoom = 1 }) {
  const [src, setSrc] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!relativePath) {
      return undefined;
    }
    let active = true;
    let objectUrl = "";
    const loadImage = async () => {
      try {
        setLoading(true);
        setError("");
        const clean = String(relativePath).replace(/^\/+/, "");
        const res = await axios.get(`${API}/files/${clean}`, {
          responseType: "blob",
          headers: { Authorization: `Bearer ${localStorage.getItem("token")}` },
        });
        objectUrl = URL.createObjectURL(res.data);
        if (active) setSrc(objectUrl);
      } catch {
        if (active) setError("Image preview unavailable");
      } finally {
        if (active) setLoading(false);
      }
    };
    loadImage();
    return () => {
      active = false;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [relativePath]);

  if (!relativePath) {
    return (
      <Typography variant="body2" color="text.secondary">
        No image available.
      </Typography>
    );
  }
  if (loading) {
    return (
      <Box sx={{ display: "flex", justifyContent: "center", py: 4 }}>
        <CircularProgress size={28} />
      </Box>
    );
  }
  if (error || !src) {
    return (
      <Typography variant="body2" color="text.secondary">
        {error || "Preview unavailable"}
      </Typography>
    );
  }
  return (
    <Box
      component="img"
      src={src}
      alt={alt}
      sx={{
        maxWidth: "100%",
        transform: `scale(${zoom})`,
        transformOrigin: "top left",
        transition: "transform 0.15s ease",
        borderRadius: 1.5,
        border: "1px solid #e2e8f0",
        ...sx,
      }}
    />
  );
}

export default ProtectedImage;
