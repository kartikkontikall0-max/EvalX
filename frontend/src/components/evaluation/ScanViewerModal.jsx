import {
  Alert,
  Box,
  Button,
  Chip,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  IconButton,
  Stack,
  Tooltip,
  Typography,
} from "@mui/material";
import NavigateBeforeIcon from "@mui/icons-material/NavigateBefore";
import NavigateNextIcon from "@mui/icons-material/NavigateNext";
import ZoomInIcon from "@mui/icons-material/ZoomIn";
import ZoomOutIcon from "@mui/icons-material/ZoomOut";
import RestartAltIcon from "@mui/icons-material/RestartAlt";

import ProtectedImage from "../common/ProtectedImage";

function ScanViewerModal({
  open,
  onClose,
  pages,
  pageIndex,
  onPageChange,
  fallbackFilePath,
  zoom,
  onZoomChange,
  flaggedRegions,
  diagrams,
  studentName,
  questionLabel,
}) {
  const activePage = pages?.[pageIndex] || null;
  const targetPath = activePage?.image_path || fallbackFilePath;
  const isRawPdf = String(targetPath || "").toLowerCase().endsWith(".pdf");

  return (
    <Dialog open={open} onClose={onClose} maxWidth="lg" fullWidth>
      <DialogTitle sx={{ pb: 1.5, borderBottom: "1px solid #E2E8F0" }}>
        <Stack
          direction={{ xs: "column", sm: "row" }}
          justifyContent="space-between"
          alignItems={{ xs: "flex-start", sm: "center" }}
          gap={1}
        >
          <Box>
            <Typography variant="h6" fontWeight={700}>
              Original Handwritten Answer Sheet — {studentName}
            </Typography>
            <Typography variant="caption" color="text.secondary">
              {questionLabel}
              {activePage?.ocr_confidence != null ? ` • Page OCR Confidence: ${activePage.ocr_confidence}%` : ""}
            </Typography>
          </Box>

          <Stack direction="row" spacing={1} alignItems="center">
            {pages?.length > 1 && (
              <Stack direction="row" spacing={0.5} alignItems="center" sx={{ bgcolor: "#F1F5F9", px: 1, py: 0.25, borderRadius: 1.5 }}>
                <IconButton size="small" disabled={pageIndex <= 0} onClick={() => onPageChange(pageIndex - 1)}>
                  <NavigateBeforeIcon fontSize="small" />
                </IconButton>
                <Typography variant="caption" fontWeight={700}>
                  Page {activePage?.page_number || pageIndex + 1} / {pages.length}
                </Typography>
                <IconButton size="small" disabled={pageIndex >= pages.length - 1} onClick={() => onPageChange(pageIndex + 1)}>
                  <NavigateNextIcon fontSize="small" />
                </IconButton>
              </Stack>
            )}

            <Tooltip title="Zoom Out">
              <IconButton size="small" onClick={() => onZoomChange(Math.max(0.5, +(zoom - 0.2).toFixed(1)))}>
                <ZoomOutIcon fontSize="small" />
              </IconButton>
            </Tooltip>
            <Typography variant="caption" fontWeight={700}>
              {Math.round(zoom * 100)}%
            </Typography>
            <Tooltip title="Zoom In">
              <IconButton size="small" onClick={() => onZoomChange(Math.min(3.0, +(zoom + 0.2).toFixed(1)))}>
                <ZoomInIcon fontSize="small" />
              </IconButton>
            </Tooltip>
            <Tooltip title="Reset Zoom">
              <IconButton size="small" onClick={() => onZoomChange(1)}>
                <RestartAltIcon fontSize="small" />
              </IconButton>
            </Tooltip>
          </Stack>
        </Stack>
      </DialogTitle>

      <DialogContent sx={{ bgcolor: "#F8FAFC", p: 2.5 }}>
        {flaggedRegions?.length > 0 && (
          <Alert severity="warning" sx={{ mb: 2 }}>
            <b>{flaggedRegions.length} uncertain OCR region(s)</b> detected — inspect handwriting carefully around:{" "}
            {flaggedRegions
              .slice(0, 4)
              .map((r) => r.text || `Line ${r.line_index ?? "?"}`)
              .join(", ")}
          </Alert>
        )}

        <Box
          sx={{
            maxHeight: "65vh",
            overflow: "auto",
            bgcolor: "#E2E8F0",
            p: 2,
            borderRadius: 2,
            display: "flex",
            justifyContent: "center",
          }}
        >
          {isRawPdf ? (
            <Alert severity="info">
              This sheet does not have rendered page images stored yet; inspect OCR text or re-run OCR to generate page images.
            </Alert>
          ) : (
            <ProtectedImage relativePath={targetPath} alt="Original Handwritten Sheet" zoom={zoom} />
          )}
        </Box>

        {diagrams?.length > 0 && (
          <Box sx={{ mt: 2.5 }}>
            <Typography variant="subtitle2" fontWeight={700} sx={{ mb: 1 }}>
              Extracted Diagrams for {questionLabel} ({diagrams.length})
            </Typography>
            <Stack direction="row" flexWrap="wrap" gap={2}>
              {diagrams.map((d, idx) => (
                <Box
                  key={d.id}
                  sx={{
                    p: 1.5,
                    bgcolor: "#FFFFFF",
                    border: "1px solid #CBD5E1",
                    borderRadius: 2,
                    width: { xs: "100%", sm: 280 },
                  }}
                >
                  <Stack direction="row" justifyContent="space-between" alignItems="center" sx={{ mb: 1 }}>
                    <Chip size="small" label={`Diagram ${idx + 1} (${d.diagram_type || "visual"})`} variant="outlined" />
                    <Typography variant="caption" fontWeight={700}>
                      Page {d.page_number}
                    </Typography>
                  </Stack>
                  <ProtectedImage relativePath={d.image_path} alt={`Diagram ${idx + 1}`} />
                </Box>
              ))}
            </Stack>
          </Box>
        )}
      </DialogContent>

      <DialogActions sx={{ px: 3, py: 1.5 }}>
        <Button onClick={onClose} variant="contained" sx={{ textTransform: "none" }}>
          Close Viewer
        </Button>
      </DialogActions>
    </Dialog>
  );
}

export default ScanViewerModal;
