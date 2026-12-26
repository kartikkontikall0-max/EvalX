import { useMemo, useState } from "react";
import {
  Accordion,
  AccordionDetails,
  AccordionSummary,
  Alert,
  Box,
  Button,
  Chip,
  Divider,
  Grid,
  IconButton,
  Paper,
  Stack,
  Tab,
  Tabs,
  TextField,
  Tooltip,
  Typography,
} from "@mui/material";
import EditIcon from "@mui/icons-material/Edit";
import ExpandMoreIcon from "@mui/icons-material/ExpandMore";
import ImageIcon from "@mui/icons-material/Image";
import NavigateBeforeIcon from "@mui/icons-material/NavigateBefore";
import NavigateNextIcon from "@mui/icons-material/NavigateNext";
import OpenInFullIcon from "@mui/icons-material/OpenInFull";
import ZoomInIcon from "@mui/icons-material/ZoomIn";
import ZoomOutIcon from "@mui/icons-material/ZoomOut";

import ProtectedImage from "../common/ProtectedImage";

function extractRubricLines(modelAnswer) {
  if (!modelAnswer) return [];
  const lines = String(modelAnswer).splitlines ? modelAnswer.splitlines() : String(modelAnswer).split(/\r?\n/);
  return lines
    .map((l) => l.trim())
    .filter((l) => /\b\d+(?:\.\d+)?\s*marks?\b/i.test(l) && l.length <= 160)
    .slice(0, 6);
}

function HighlightedText({ text, matchedConcepts = [], uncertainSnippets = [] }) {
  const rendered = useMemo(() => {
    const raw = String(text || "");
    if (!raw) return ["-"];

    const phrases = [];
    matchedConcepts.forEach((c) => {
      const clean = String(c || "").trim();
      if (clean.length >= 4 && clean.length <= 60) {
        phrases.push({ text: clean, kind: "match" });
      }
    });
    uncertainSnippets.forEach((u) => {
      const clean = String(u?.text || u || "").trim();
      if (clean.length >= 3 && clean.length <= 60) {
        phrases.push({ text: clean, kind: "uncertain" });
      }
    });

    if (phrases.length === 0) return [raw];

    // Deduplicate longest-first to build one clean regex
    const unique = [];
    const seen = new Set();
    phrases
      .sort((a, b) => b.text.length - a.text.length)
      .slice(0, 14)
      .forEach((p) => {
        const low = p.text.toLowerCase();
        if (!seen.has(low)) {
          seen.add(low);
          unique.push(p);
        }
      });

    const escaped = unique.map((p) => p.text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
    if (escaped.length === 0) return [raw];

    const rx = new RegExp(`(${escaped.join("|")})`, "gi");
    const kindByLower = new Map(unique.map((p) => [p.text.toLowerCase(), p.kind]));

    return raw.split(rx).map((part, idx) => {
      const kind = kindByLower.get(part.toLowerCase());
      if (kind === "match") {
        return (
          <Box
            key={idx}
            component="mark"
            sx={{ bgcolor: "#DCFCE7", color: "#14532D", px: 0.4, borderRadius: 0.5 }}
          >
            {part}
          </Box>
        );
      }
      if (kind === "uncertain") {
        return (
          <Box
            key={idx}
            component="mark"
            sx={{
              bgcolor: "#FEF3C7",
              color: "#78350F",
              borderBottom: "2px dashed #D97706",
              px: 0.4,
              borderRadius: 0.5,
            }}
          >
            {part}
          </Box>
        );
      }
      return part;
    });
  }, [text, matchedConcepts, uncertainSnippets]);

  return (
    <Typography
      variant="body1"
      sx={{
        fontSize: "0.95rem",
        lineHeight: 1.75,
        whiteSpace: "pre-wrap",
        overflowWrap: "anywhere",
        wordBreak: "break-word",
        color: "#0F172A",
      }}
    >
      {rendered}
    </Typography>
  );
}

function AnswerComparisonPanels({
  answer,
  ocrDraft,
  onOcrDraftChange,
  editingOcr,
  onToggleEditingOcr,
  onSaveOcr,
  saving,
  isApproved,
  pageIndex,
  onPageChange,
  zoom,
  onZoomChange,
  onOpenFullScan,
}) {
  const [rightTab, setRightTab] = useState("text"); // "text" | "scan"
  const [showRawOcr, setShowRawOcr] = useState(false);

  if (!answer) return null;

  const rubricLines = extractRubricLines(answer.model_answer);
  const matched = answer.correct_concepts || [];
  const missing = answer.missing_concepts || [];
  const flagged = answer.ocr_flagged_regions || [];
  const activePages = answer.pages || [];
  const currentPage = activePages[pageIndex] || null;
  const displayStudentText = answer.ocr_corrected_text || answer.answer_text || "";
  const hasCorrectedText = Boolean(
    answer.ocr_corrected_text && answer.ocr_corrected_text !== answer.answer_text
  );
  const ocrHoldFlags = flagged.filter(
    (f) => f.kind === "ocr_loop_fallback" || f.kind === "ocr_incomplete_or_looped"
  );
  const isOcrHold = answer.status === "OCR Review Required" || ocrHoldFlags.length > 0;
  const readerEvidence = currentPage?.reader_evidence || null;
  const rotationDeg = Math.round(Number(currentPage?.rotation_applied || 0));

  return (
    <Grid container spacing={2} alignItems="stretch" sx={{ mb: 2.5, width: "100%", maxWidth: "100%", minWidth: 0 }}>
      {/* LEFT PANEL: MODEL ANSWER / ANSWER KEY */}
      <Grid size={{ xs: 12, lg: 6 }} sx={{ minWidth: 0 }}>
        <Paper
          elevation={0}
          sx={{
            p: { xs: 1.75, sm: 2.5 },
            height: "100%",
            width: "100%",
            maxWidth: "100%",
            minWidth: 0,
            borderRadius: 2.5,
            border: "1px solid #E2E8F0",
            bgcolor: "#FFFFFF",
            display: "flex",
            flexDirection: "column",
            gap: 2,
          }}
        >
          <Stack direction="row" justifyContent="space-between" alignItems="center" flexWrap="wrap" gap={1}>
            <Box>
              <Typography variant="overline" sx={{ color: "#15803D", fontWeight: 800, letterSpacing: 1 }}>
                MODEL ANSWER & KEY
              </Typography>
              <Typography variant="subtitle1" fontWeight={700} color="#0F172A">
                Question {answer.question_number} ({answer.section || "A"})
              </Typography>
            </Box>
            <Stack direction="row" spacing={1}>
              <Chip
                size="small"
                label={`Max ${answer.max_marks} Marks`}
                sx={{ bgcolor: "#EEF2FF", color: "#3730A3", fontWeight: 700 }}
              />
              {Boolean(answer.diagram_expected) && (
                <Chip
                  size="small"
                  label={`Diagram Expected (${answer.max_diagram_marks ?? 0}m)`}
                  color="secondary"
                  variant="outlined"
                />
              )}
            </Stack>
          </Stack>

          {/* Original Question */}
          <Box sx={{ p: 1.75, borderRadius: 2, bgcolor: "#F8FAFC", border: "1px solid #E2E8F0" }}>
            <Typography variant="caption" fontWeight={700} color="#475569">
              ORIGINAL QUESTION
            </Typography>
            <Typography variant="body1" sx={{ mt: 0.5, fontSize: "0.95rem", lineHeight: 1.65, fontWeight: 500, whiteSpace: "pre-wrap" }}>
              {answer.question_text}
            </Typography>
          </Box>

          {/* Official Model Answer */}
          <Box sx={{ flex: 1, display: "flex", flexDirection: "column" }}>
            <Typography variant="caption" fontWeight={700} color="#15803D" sx={{ mb: 0.75 }}>
              OFFICIAL MODEL ANSWER
            </Typography>
            <Box
              sx={{
                flex: 1,
                p: 2,
                borderRadius: 2,
                bgcolor: "#F0FDF4",
                border: "1px solid #BBF7D0",
                minHeight: 210,
                maxHeight: 360,
                overflowY: "auto",
              }}
            >
              <Typography
                variant="body1"
                sx={{ fontSize: "0.95rem", lineHeight: 1.75, whiteSpace: "pre-wrap", overflowWrap: "anywhere", wordBreak: "break-word", color: "#0F172A" }}
              >
                {answer.model_answer || "No model answer provided for this question."}
              </Typography>
            </Box>
          </Box>

          {/* Expected Concepts, Keywords & Rubric */}
          {(matched.length > 0 || missing.length > 0 || rubricLines.length > 0) && (
            <Stack spacing={1.25} sx={{ pt: 1, borderTop: "1px solid #F1F5F9" }}>
              {(matched.length > 0 || missing.length > 0) && (
                <Box>
                  <Typography variant="caption" fontWeight={700} color="#475569">
                    EXPECTED CONCEPTS & KEYWORDS
                  </Typography>
                  <Stack direction="row" flexWrap="wrap" gap={0.75} sx={{ mt: 0.6 }}>
                    {matched.map((c, idx) => (
                      <Chip key={`m-${idx}`} size="small" label={`✓ ${c}`} color="success" variant="outlined" />
                    ))}
                    {missing.map((c, idx) => (
                      <Chip key={`x-${idx}`} size="small" label={`Missing: ${c}`} color="warning" variant="outlined" />
                    ))}
                  </Stack>
                </Box>
              )}

              {rubricLines.length > 0 && (
                <Box>
                  <Typography variant="caption" fontWeight={700} color="#475569">
                    MARKING RUBRIC
                  </Typography>
                  <Stack spacing={0.25} sx={{ mt: 0.4 }}>
                    {rubricLines.map((line, idx) => (
                      <Typography key={idx} variant="caption" color="text.secondary" sx={{ display: "block" }}>
                        {line}
                      </Typography>
                    ))}
                  </Stack>
                </Box>
              )}
            </Stack>
          )}
        </Paper>
      </Grid>

      {/* RIGHT PANEL: STUDENT ANSWER + OCR + SCAN PREVIEW */}
      <Grid size={{ xs: 12, lg: 6 }} sx={{ minWidth: 0 }}>
        <Paper
          elevation={0}
          sx={{
            p: { xs: 1.75, sm: 2.5 },
            height: "100%",
            width: "100%",
            maxWidth: "100%",
            minWidth: 0,
            borderRadius: 2.5,
            border: "1px solid #E2E8F0",
            bgcolor: "#FFFFFF",
            display: "flex",
            flexDirection: "column",
            gap: 1.75,
          }}
        >
          <Stack direction="row" justifyContent="space-between" alignItems="center" flexWrap="wrap" gap={1}>
            <Box>
              <Typography variant="overline" sx={{ color: "#1D4ED8", fontWeight: 800, letterSpacing: 1 }}>
                STUDENT ANSWER & EVIDENCE
              </Typography>
              <Stack direction="row" spacing={1} alignItems="center" flexWrap="wrap">
                <Typography variant="subtitle1" fontWeight={700} color="#0F172A">
                  {answer.student_name}
                </Typography>
                {answer.ocr_confidence != null && (
                  <Chip
                    size="small"
                    label={`OCR ${answer.ocr_confidence}%`}
                    color={answer.ocr_confidence >= 75 ? "success" : "warning"}
                    variant="outlined"
                  />
                )}
                {hasCorrectedText && (
                  <Chip size="small" label="OCR Edited" color="info" variant="outlined" />
                )}
                {rotationDeg > 0 && (
                  <Chip size="small" label={`Rotated ${rotationDeg}°`} variant="outlined" />
                )}
                {readerEvidence?.was_split && (
                  <Chip
                    size="small"
                    label={`Spread: ${readerEvidence.region_label === "right_page" ? "Right Page" : "Left Page"}`}
                    variant="outlined"
                  />
                )}
                {isOcrHold && !hasCorrectedText && (
                  <Chip size="small" label="OCR Review Required" color="error" variant="outlined" />
                )}
              </Stack>
            </Box>

            <Stack direction="row" spacing={1} alignItems="center">
              <Button
                size="small"
                variant="outlined"
                startIcon={<OpenInFullIcon fontSize="small" />}
                onClick={onOpenFullScan}
                sx={{ textTransform: "none", fontWeight: 600 }}
              >
                Full Scan
              </Button>
              {!editingOcr && !answer.is_missing_answer && (
                <Button
                  size="small"
                  variant="outlined"
                  startIcon={<EditIcon fontSize="small" />}
                  onClick={() => {
                    setRightTab("text");
                    onToggleEditingOcr(true);
                  }}
                  sx={{ textTransform: "none", fontWeight: 600 }}
                >
                  Correct OCR
                </Button>
              )}
            </Stack>
          </Stack>

          <Tabs
            value={rightTab}
            onChange={(_, val) => setRightTab(val)}
            variant="scrollable"
            scrollButtons="auto"
            allowScrollButtonsMobile
            sx={{ minHeight: 36, borderBottom: "1px solid #E2E8F0", maxWidth: "100%" }}
          >
            <Tab value="text" label="Extracted Answer" sx={{ minHeight: 36, textTransform: "none", fontWeight: 600 }} />
            <Tab
              value="scan"
              label={`Original Handwritten Scan${activePages.length ? ` (${activePages.length})` : ""}`}
              sx={{ minHeight: 36, textTransform: "none", fontWeight: 600 }}
            />
          </Tabs>

          {isOcrHold && !hasCorrectedText && (
            <Alert
              severity="warning"
              sx={{ py: 0.75 }}
              action={
                activePages.length > 0 ? (
                  <Button
                    color="inherit"
                    size="small"
                    onClick={() => {
                      const targetPageNum = ocrHoldFlags[0]?.page || activePages.find((p) => p?.reader_evidence?.incomplete_ocr)?.page_number || activePages[0]?.page_number;
                      const targetIdx = activePages.findIndex((p) => p.page_number === targetPageNum);
                      if (targetIdx >= 0) onPageChange(targetIdx);
                      setRightTab("scan");
                    }}
                    sx={{ textTransform: "none", fontWeight: 700, whiteSpace: "nowrap" }}
                  >
                    Inspect Page {ocrHoldFlags[0]?.page || activePages.find((p) => p?.reader_evidence?.incomplete_ocr)?.page_number || 1} Scan
                  </Button>
                ) : null
              }
            >
              <b>
                AI Semantic Grading Held for Page{" "}
                {ocrHoldFlags[0]?.page || activePages.find((p) => p?.reader_evidence?.incomplete_ocr)?.page_number || answer.page_number || 1}
                {ocrHoldFlags[0]?.region_label ? ` (${ocrHoldFlags[0].region_label})` : ""}:
              </b>{" "}
              {ocrHoldFlags[0]?.reason ||
                "This page region triggered a loop fallback or had incomplete OCR. Compare the extracted text below with the original scan, then save via Correct OCR to grade."}
            </Alert>
          )}

          {flagged.length > 0 && (
            <Alert severity="warning" sx={{ py: 0.5 }}>
              <b>{flagged.length} uncertain OCR region(s)</b> highlighted in amber — verify against the original scan.
            </Alert>
          )}

          {rightTab === "text" ? (
            <Box sx={{ flex: 1, display: "flex", flexDirection: "column", gap: 1.5 }}>
              {editingOcr ? (
                <Stack spacing={1.5}>
                  <TextField
                    multiline
                    minRows={9}
                    maxRows={16}
                    fullWidth
                    value={ocrDraft}
                    onChange={(e) => onOcrDraftChange(e.target.value)}
                    label="Correct OCR Extracted Answer"
                  />
                  <Stack direction="row" spacing={1} flexWrap="wrap" useFlexGap>
                    <Button
                      variant="contained"
                      size="small"
                      disabled={saving || isApproved}
                      onClick={() => onSaveOcr(true)}
                      sx={{ textTransform: "none" }}
                    >
                      Save OCR & Re-Evaluate AI
                    </Button>
                    <Button
                      variant="outlined"
                      size="small"
                      disabled={saving}
                      onClick={() => onSaveOcr(false)}
                      sx={{ textTransform: "none" }}
                    >
                      Save Text Only
                    </Button>
                    <Button
                      variant="text"
                      size="small"
                      disabled={saving}
                      onClick={() => onToggleEditingOcr(false)}
                      sx={{ textTransform: "none" }}
                    >
                      Cancel
                    </Button>
                  </Stack>
                  {isApproved && (
                    <Typography variant="caption" color="text.secondary">
                      AI re-evaluation is locked because teacher marks are approved. Reopen evaluation first if you want AI to re-score.
                    </Typography>
                  )}
                </Stack>
              ) : (
                <>
                  <Box
                    sx={{
                      flex: 1,
                      p: 2,
                      borderRadius: 2,
                      bgcolor: "#F8FAFC",
                      border: "1px solid #CBD5E1",
                      minHeight: 210,
                      maxHeight: 360,
                      overflowY: "auto",
                    }}
                  >
                    <HighlightedText
                      text={
                        answer.is_missing_answer || !displayStudentText.trim()
                          ? `No student answer detected for Q${answer.question_number}.`
                          : displayStudentText
                      }
                      matchedConcepts={matched}
                      uncertainSnippets={flagged}
                    />
                  </Box>

                  {hasCorrectedText && (
                    <Box>
                      <Button
                        size="small"
                        variant="text"
                        onClick={() => setShowRawOcr((v) => !v)}
                        sx={{ textTransform: "none", px: 0 }}
                      >
                        {showRawOcr ? "Hide Original Raw OCR" : "View Original Raw OCR Output"}
                      </Button>
                      {showRawOcr && (
                        <Box
                          sx={{
                            mt: 0.75,
                            p: 1.5,
                            borderRadius: 1.5,
                            bgcolor: "#F1F5F9",
                            border: "1px solid #CBD5E1",
                            maxHeight: 150,
                            overflowY: "auto",
                          }}
                        >
                          <Typography variant="body2" sx={{ whiteSpace: "pre-wrap", color: "#475569" }}>
                            {answer.answer_text}
                          </Typography>
                        </Box>
                      )}
                    </Box>
                  )}
                </>
              )}
            </Box>
          ) : (
            <Box sx={{ flex: 1, display: "flex", flexDirection: "column", gap: 1 }}>
              <Stack direction="row" justifyContent="space-between" alignItems="center" sx={{ bgcolor: "#F8FAFC", px: 1.25, py: 0.5, borderRadius: 1.5 }}>
                {activePages.length > 0 ? (
                  <Stack direction="row" spacing={0.5} alignItems="center">
                    <IconButton size="small" disabled={pageIndex <= 0} onClick={() => onPageChange(pageIndex - 1)}>
                      <NavigateBeforeIcon fontSize="small" />
                    </IconButton>
                    <Typography variant="caption" fontWeight={700}>
                      Page {currentPage?.page_number || 1} of {activePages.length}
                    </Typography>
                    <IconButton size="small" disabled={pageIndex >= activePages.length - 1} onClick={() => onPageChange(pageIndex + 1)}>
                      <NavigateNextIcon fontSize="small" />
                    </IconButton>
                  </Stack>
                ) : (
                  <Typography variant="caption" color="text.secondary">
                    Uploaded Answer Sheet
                  </Typography>
                )}

                <Stack direction="row" spacing={0.5} alignItems="center">
                  <Tooltip title="Zoom Out">
                    <IconButton size="small" onClick={() => onZoomChange(Math.max(0.6, +(zoom - 0.2).toFixed(1)))}>
                      <ZoomOutIcon fontSize="small" />
                    </IconButton>
                  </Tooltip>
                  <Typography variant="caption" fontWeight={700}>
                    {Math.round(zoom * 100)}%
                  </Typography>
                  <Tooltip title="Zoom In">
                    <IconButton size="small" onClick={() => onZoomChange(Math.min(2.4, +(zoom + 0.2).toFixed(1)))}>
                      <ZoomInIcon fontSize="small" />
                    </IconButton>
                  </Tooltip>
                </Stack>
              </Stack>

              <Box sx={{ flex: 1, minHeight: 260, maxHeight: 400, overflow: "auto", bgcolor: "#E2E8F0", p: 1.5, borderRadius: 2 }}>
                <ProtectedImage
                  relativePath={currentPage?.image_path || answer.answer_sheet_file_path}
                  alt="Original Answer Sheet"
                  zoom={zoom}
                />
              </Box>
            </Box>
          )}

          {/* Multi-Reader Evidence & Disagreement Drawer */}
          {(readerEvidence?.raw_readers_preview || flagged.some((f) => f.alternate_reading) || activePages.some((p) => p?.reader_evidence?.incomplete_ocr)) && (
            <Accordion defaultExpanded={isOcrHold} disableGutters elevation={0} sx={{ border: "1px solid #E2E8F0", borderRadius: 2, "&:before": { display: "none" } }}>
              <AccordionSummary expandIcon={<ExpandMoreIcon />} sx={{ minHeight: 40 }}>
                <Typography variant="caption" fontWeight={700} color="#475569">
                  MULTI-READER OCR EVIDENCE ({currentPage?.ocr_method || "hybrid"})
                  {readerEvidence?.summary?.verified_ratio != null
                    ? ` • Verified ${Math.round(readerEvidence.summary.verified_ratio * 100)}%`
                    : ""}
                </Typography>
              </AccordionSummary>
              <AccordionDetails sx={{ pt: 0, maxHeight: 240, overflowY: "auto" }}>
                {activePages.length > 0 && (
                  <Stack direction="row" flexWrap="wrap" gap={0.75} sx={{ mb: 1.25 }}>
                    {activePages.map((pg, pIdx) => {
                      const inc = Boolean(pg?.reader_evidence?.incomplete_ocr || pg?.reader_evidence?.fallback_used);
                      const reg = pg?.reader_evidence?.region_label;
                      return (
                        <Chip
                          key={pg.page_number}
                          size="small"
                          clickable
                          onClick={() => onPageChange(pIdx)}
                          color={inc ? "warning" : "success"}
                          variant={pIdx === pageIndex ? "filled" : "outlined"}
                          label={`Page ${pg.page_number}${reg && reg !== "full" ? ` (${reg})` : ""}: ${inc ? "OCR Review" : "OK"}`}
                        />
                      );
                    })}
                  </Stack>
                )}
                {flagged.filter((f) => f.alternate_reading).length > 0 && (
                  <Stack spacing={0.5} sx={{ mb: 1.5 }}>
                    <Typography variant="caption" fontWeight={700} color="#92400E">
                      Uncertain Word Disagreements:
                    </Typography>
                    {flagged
                      .filter((f) => f.alternate_reading)
                      .slice(0, 12)
                      .map((f, idx) => (
                        <Typography key={idx} variant="caption" sx={{ display: "block", color: "#334155", overflowWrap: "anywhere" }}>
                          <b>{f.text}</b> → {f.alternate_reading} ({f.reason})
                        </Typography>
                      ))}
                  </Stack>
                )}
                {readerEvidence?.raw_readers_preview && (
                  <Stack spacing={1}>
                    {Object.entries(readerEvidence.raw_readers_preview).map(([readerKey, txt]) =>
                      txt ? (
                        <Box key={readerKey} sx={{ p: 1, borderRadius: 1.5, bgcolor: "#F8FAFC", border: "1px solid #E2E8F0" }}>
                          <Typography variant="caption" fontWeight={700} color="#1E293B" display="block">
                            {readerKey}
                          </Typography>
                          <Typography variant="caption" sx={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere", color: "#475569" }}>
                            {txt}
                          </Typography>
                        </Box>
                      ) : null
                    )}
                  </Stack>
                )}
              </AccordionDetails>
            </Accordion>
          )}

          {/* Extracted Diagrams Preview Strip */}
          {answer.diagrams?.length > 0 && (
            <Box sx={{ pt: 1.25, borderTop: "1px solid #F1F5F9" }}>
              <Divider sx={{ display: "none" }} />
              <Stack direction="row" justifyContent="space-between" alignItems="center" sx={{ mb: 1 }}>
                <Typography variant="caption" fontWeight={700} color="#475569" sx={{ display: "flex", alignItems: "center", gap: 0.5 }}>
                  <ImageIcon fontSize="small" color="secondary" />
                  EXTRACTED DIAGRAMS ({answer.diagrams.length})
                </Typography>
                <Button size="small" onClick={onOpenFullScan} sx={{ textTransform: "none", py: 0 }}>
                  Inspect in Viewer
                </Button>
              </Stack>
              <Stack direction="row" spacing={1.5} sx={{ overflowX: "auto", pb: 0.5 }}>
                {answer.diagrams.map((d, idx) => (
                  <Box
                    key={d.id}
                    sx={{
                      p: 1,
                      borderRadius: 1.5,
                      border: "1px solid #CBD5E1",
                      bgcolor: "#F8FAFC",
                      minWidth: 160,
                      maxWidth: 210,
                    }}
                  >
                    <Typography variant="caption" fontWeight={700} display="block" sx={{ mb: 0.5 }}>
                      Diag {idx + 1} ({d.ai_suggested_marks ?? 0}/{d.max_diagram_marks ?? 0}m)
                    </Typography>
                    <ProtectedImage relativePath={d.image_path} alt={`Diagram ${idx + 1}`} sx={{ maxHeight: 110, objectFit: "contain" }} />
                  </Box>
                ))}
              </Stack>
            </Box>
          )}
        </Paper>
      </Grid>
    </Grid>
  );
}

export default AnswerComparisonPanels;
