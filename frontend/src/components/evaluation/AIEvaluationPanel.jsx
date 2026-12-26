import {
  Accordion,
  AccordionDetails,
  AccordionSummary,
  Alert,
  Box,
  Button,
  Card,
  CardContent,
  Chip,
  Grid,
  Paper,
  Stack,
  TextField,
  Typography,
} from "@mui/material";
import ExpandMoreIcon from "@mui/icons-material/ExpandMore";
import ImageIcon from "@mui/icons-material/Image";

import ProtectedImage from "../common/ProtectedImage";

function AIEvaluationPanel({
  answer,
  diagEdits,
  onDiagEditChange,
  onSaveDiagramReview,
  saving,
}) {
  if (!answer) return null;

  const correct = answer.correct_concepts || [];
  const missing = answer.missing_concepts || [];
  const alternatives = answer.valid_alternative_explanations || [];
  const incorrect = answer.incorrect_concepts || [];
  const totalConcepts = correct.length + missing.length;
  const conceptCoverage =
    totalConcepts > 0 ? Math.round((correct.length / totalConcepts) * 100) : null;

  return (
    <Paper
      elevation={0}
      sx={{
        p: { xs: 1.75, sm: 2.5 },
        mb: 2.5,
        width: "100%",
        maxWidth: "100%",
        minWidth: 0,
        borderRadius: 2.5,
        border: "1px solid #E2E8F0",
        bgcolor: "#FFFFFF",
      }}
    >
      <Stack
        direction={{ xs: "column", sm: "row" }}
        justifyContent="space-between"
        alignItems={{ xs: "flex-start", sm: "center" }}
        gap={1}
        sx={{ mb: 2 }}
      >
        <Box>
          <Typography variant="subtitle1" fontWeight={700} color="#0F172A">
            AI Evaluation Summary
          </Typography>
          <Typography variant="caption" color="text.secondary">
            Automated semantic assessment, concept coverage, and deduction notes
          </Typography>
        </Box>
        {Boolean(answer.needs_review) && (
          <Chip
            size="small"
            color="warning"
            label="Flagged for Careful Review"
            sx={{ fontWeight: 700 }}
          />
        )}
      </Stack>

      {/* Clean Compact Metric Row */}
      <Grid container spacing={2} sx={{ mb: 2 }}>
        <Grid size={{ xs: 6, sm: 3 }}>
          <Box sx={{ p: 1.5, borderRadius: 2, bgcolor: "#EEF2FF", border: "1px solid #C7D2FE" }}>
            <Typography variant="caption" color="#4338CA" fontWeight={700}>
              AI SUGGESTED MARKS
            </Typography>
            <Typography variant="h6" fontWeight={800} color="#312E81">
              {answer.ai_marks ?? "-"} / {answer.max_marks}
            </Typography>
          </Box>
        </Grid>

        <Grid size={{ xs: 6, sm: 3 }}>
          <Box sx={{ p: 1.5, borderRadius: 2, bgcolor: "#F8FAFC", border: "1px solid #E2E8F0" }}>
            <Typography variant="caption" color="text.secondary" fontWeight={700}>
              AI CONFIDENCE
            </Typography>
            <Typography variant="h6" fontWeight={800} color="#0F172A">
              {answer.ai_confidence != null ? `${Math.round(answer.ai_confidence * 100)}%` : "—"}
            </Typography>
          </Box>
        </Grid>

        <Grid size={{ xs: 6, sm: 3 }}>
          <Box sx={{ p: 1.5, borderRadius: 2, bgcolor: "#F8FAFC", border: "1px solid #E2E8F0" }}>
            <Typography variant="caption" color="text.secondary" fontWeight={700}>
              CONCEPT COVERAGE
            </Typography>
            <Typography variant="h6" fontWeight={800} color="#0F172A">
              {conceptCoverage != null ? `${conceptCoverage}% (${correct.length}/${totalConcepts})` : "—"}
            </Typography>
          </Box>
        </Grid>

        <Grid size={{ xs: 6, sm: 3 }}>
          <Box sx={{ p: 1.5, borderRadius: 2, bgcolor: "#F8FAFC", border: "1px solid #E2E8F0" }}>
            <Typography variant="caption" color="text.secondary" fontWeight={700}>
              DIAGRAM MARKS
            </Typography>
            <Typography variant="h6" fontWeight={800} color="#0F172A">
              {answer.diagram_marks != null
                ? `${answer.diagram_marks} / ${answer.max_diagram_marks ?? 0}`
                : answer.diagrams?.length
                  ? `0 / ${answer.max_diagram_marks ?? 0}`
                  : "N/A"}
            </Typography>
          </Box>
        </Grid>
      </Grid>

      {/* Concept Tags */}
      {(correct.length > 0 || missing.length > 0 || alternatives.length > 0 || incorrect.length > 0) && (
        <Grid container spacing={2} sx={{ mb: 2 }}>
          {correct.length > 0 && (
            <Grid size={{ xs: 12, md: 6 }}>
              <Typography variant="caption" fontWeight={700} color="success.main">
                CORRECT CONCEPTS ({correct.length})
              </Typography>
              <Stack direction="row" flexWrap="wrap" gap={0.75} sx={{ mt: 0.5 }}>
                {correct.map((c, idx) => (
                  <Chip key={idx} size="small" label={c} color="success" variant="outlined" />
                ))}
              </Stack>
            </Grid>
          )}

          {missing.length > 0 && (
            <Grid size={{ xs: 12, md: 6 }}>
              <Typography variant="caption" fontWeight={700} color="warning.dark">
                MISSING CONCEPTS / DEDUCTIONS ({missing.length})
              </Typography>
              <Stack direction="row" flexWrap="wrap" gap={0.75} sx={{ mt: 0.5 }}>
                {missing.map((c, idx) => (
                  <Chip key={idx} size="small" label={c} color="warning" variant="outlined" />
                ))}
              </Stack>
            </Grid>
          )}

          {alternatives.length > 0 && (
            <Grid size={{ xs: 12, md: 6 }}>
              <Typography variant="caption" fontWeight={700} color="info.main">
                VALID ALTERNATIVE CONCEPTS ({alternatives.length})
              </Typography>
              <Stack direction="row" flexWrap="wrap" gap={0.75} sx={{ mt: 0.5 }}>
                {alternatives.map((c, idx) => (
                  <Chip key={idx} size="small" label={c} color="info" variant="outlined" />
                ))}
              </Stack>
            </Grid>
          )}

          {incorrect.length > 0 && (
            <Grid size={{ xs: 12, md: 6 }}>
              <Typography variant="caption" fontWeight={700} color="error.main">
                CONCEPTUAL ERRORS ({incorrect.length})
              </Typography>
              <Stack direction="row" flexWrap="wrap" gap={0.75} sx={{ mt: 0.5 }}>
                {incorrect.map((c, idx) => (
                  <Chip key={idx} size="small" label={c} color="error" variant="outlined" />
                ))}
              </Stack>
            </Grid>
          )}
        </Grid>
      )}

      {/* Diagram Evaluation Cards (only shown when diagrams exist) */}
      {answer.diagrams?.length > 0 && (
        <Box sx={{ mb: 2 }}>
          <Typography variant="caption" fontWeight={700} color="#475569" sx={{ display: "flex", alignItems: "center", gap: 0.5, mb: 1 }}>
            <ImageIcon fontSize="small" color="secondary" />
            DIAGRAM EVALUATION ({answer.diagrams.length})
          </Typography>
          <Grid container spacing={2}>
            {answer.diagrams.map((diag, idx) => {
              const evalObj = diag.ai_evaluation || {};
              const edit = diagEdits?.[diag.id] || { marks: "", notes: "" };
              return (
                <Grid size={{ xs: 12, md: 6 }} key={diag.id}>
                  <Card variant="outlined" sx={{ borderRadius: 2 }}>
                    <CardContent sx={{ p: 2 }}>
                      <Stack direction="row" justifyContent="space-between" alignItems="center" sx={{ mb: 1 }}>
                        <Chip size="small" label={`Diagram ${idx + 1}: ${diag.diagram_type || "visual"}`} color="secondary" variant="outlined" />
                        <Chip size="small" label={`AI: ${diag.ai_suggested_marks ?? 0}/${diag.max_diagram_marks ?? 0}`} color="primary" />
                      </Stack>
                      <Box sx={{ mb: 1.5, maxHeight: 170, overflow: "hidden", borderRadius: 1.5 }}>
                        <ProtectedImage relativePath={diag.image_path} alt={`Diagram ${idx + 1}`} sx={{ maxHeight: 165, objectFit: "contain" }} />
                      </Box>
                      {evalObj.explanation && (
                        <Typography variant="body2" color="text.secondary" sx={{ mb: 1.5 }}>
                          {evalObj.explanation}
                        </Typography>
                      )}
                      <Stack direction={{ xs: "column", sm: "row" }} flexWrap="wrap" spacing={1} alignItems={{ xs: "stretch", sm: "center" }}>
                        <TextField
                          size="small"
                          type="number"
                          label="Diagram Marks"
                          value={edit.marks}
                          onChange={(e) => onDiagEditChange(diag.id, "marks", e.target.value)}
                          sx={{ width: { xs: "100%", sm: 120 }, flexShrink: 0 }}
                          inputProps={{ min: 0, max: diag.max_diagram_marks || 10, step: 0.25 }}
                        />
                        <TextField
                          size="small"
                          label="Notes"
                          value={edit.notes}
                          onChange={(e) => onDiagEditChange(diag.id, "notes", e.target.value)}
                          sx={{ flex: 1, minWidth: { xs: "100%", sm: 140 } }}
                        />
                        <Button
                          size="small"
                          variant="outlined"
                          onClick={() => onSaveDiagramReview(diag.id)}
                          disabled={saving}
                          sx={{ textTransform: "none", alignSelf: { xs: "flex-end", sm: "center" } }}
                        >
                          Save
                        </Button>
                      </Stack>
                    </CardContent>
                  </Card>
                </Grid>
              );
            })}
          </Grid>
        </Box>
      )}

      {/* Concise Reason + Expandable Full Reasoning */}
      {answer.status === "OCR Review Required" ? (
        <Alert severity="warning" sx={{ py: 0.75 }}>
          AI semantic evaluation is paused because OCR output for this answer was incomplete or stopped by loop protection. Review the extracted text against the original scan and use <b>Correct OCR → Save OCR &amp; Re-Evaluate AI</b> to grade it.
        </Alert>
      ) : !answer.ai_explanation ? (
        <Alert severity="info" sx={{ py: 0.5 }}>
          AI explanation is not yet available for this answer.
        </Alert>
      ) : (
        <Accordion
          elevation={0}
          sx={{
            border: "1px solid #E2E8F0",
            borderRadius: "8px !important",
            bgcolor: "#F8FAFC",
            "&:before": { display: "none" },
          }}
        >
          <AccordionSummary expandIcon={<ExpandMoreIcon />}>
            <Typography variant="body2" fontWeight={700} color="#1E293B">
              Detailed AI Reasoning & OCR Diagnostics
            </Typography>
          </AccordionSummary>
          <AccordionDetails>
            <Typography variant="body2" sx={{ whiteSpace: "pre-wrap", lineHeight: 1.65, color: "#334155" }}>
              {answer.ai_explanation}
            </Typography>
            {answer.feedback && answer.feedback !== answer.ai_explanation && (
              <Box sx={{ mt: 1.5, pt: 1.5, borderTop: "1px solid #E2E8F0" }}>
                <Typography variant="caption" fontWeight={700} color="text.secondary">
                  STORED FEEDBACK SUMMARY
                </Typography>
                <Typography variant="body2" sx={{ mt: 0.5, whiteSpace: "pre-wrap" }}>
                  {answer.feedback}
                </Typography>
              </Box>
            )}
          </AccordionDetails>
        </Accordion>
      )}
    </Paper>
  );
}

export default AIEvaluationPanel;
