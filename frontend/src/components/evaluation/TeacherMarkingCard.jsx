import {
  Alert,
  Box,
  Button,
  Chip,
  Grid,
  Paper,
  Stack,
  TextField,
  Typography,
} from "@mui/material";
import CheckCircleIcon from "@mui/icons-material/CheckCircle";
import HistoryIcon from "@mui/icons-material/History";
import ReplayIcon from "@mui/icons-material/Replay";
import SaveIcon from "@mui/icons-material/Save";

function TeacherMarkingCard({
  answer,
  teacherMarksDraft,
  onTeacherMarksChange,
  feedbackDraft,
  onFeedbackChange,
  onSaveReview,
  onApprove,
  onReopen,
  onOpenAuditLog,
  isApproved,
  isDirty,
  saving,
}) {
  if (!answer) return null;

  if (answer.is_missing_answer) {
    return (
      <Paper
        elevation={0}
        sx={{
          p: 2.5,
          borderRadius: 2.5,
          border: "1px solid #FECACA",
          bgcolor: "#FEF2F2",
        }}
      >
        <Typography variant="subtitle1" fontWeight={700} color="#991B1B">
          No Student Answer Detected for Q{answer.question_number}
        </Typography>
        <Typography variant="body2" color="#7F1D1D" sx={{ mt: 0.5 }}>
          The model answer is shown on the left, but no extracted student answer row exists for this question. Verify the original handwritten scan to confirm whether Q{answer.question_number} was left unanswered or its question heading was missed by OCR.
        </Typography>
      </Paper>
    );
  }

  return (
    <Paper
      elevation={0}
      sx={{
        p: { xs: 1.75, sm: 2.5 },
        width: "100%",
        maxWidth: "100%",
        minWidth: 0,
        borderRadius: 2.5,
        border: isApproved ? "1px solid #86EFAC" : "1px solid #E2E8F0",
        bgcolor: "#FFFFFF",
      }}
    >
      <Stack
        direction={{ xs: "column", sm: "row" }}
        justifyContent="space-between"
        alignItems={{ xs: "flex-start", sm: "center" }}
        gap={1.5}
        sx={{ mb: 2 }}
      >
        <Stack direction="row" spacing={1.5} alignItems="center" flexWrap="wrap">
          <Typography variant="subtitle1" fontWeight={700} color="#0F172A">
            Teacher Marking & Final Approval
          </Typography>
          <Chip
            size="small"
            label={answer.status || "Pending"}
            color={isApproved ? "success" : answer.status === "AI Evaluated" ? "warning" : "default"}
          />
          {isDirty && (
            <Chip size="small" label="Unsaved Changes" color="info" variant="outlined" />
          )}
        </Stack>

        <Button
          size="small"
          variant="text"
          startIcon={<HistoryIcon fontSize="small" />}
          onClick={onOpenAuditLog}
          sx={{ textTransform: "none", fontWeight: 600 }}
        >
          Audit History
        </Button>
      </Stack>

      {answer.status === "OCR Review Required" && (
        <Alert severity="warning" sx={{ mb: 2, py: 0.5 }}>
          <b>OCR Verification Required:</b> AI semantic grading was held because raw OCR was incomplete or triggered a repetition-loop fallback. Inspect the scan above, fix any missing/uncertain words with <b>Correct OCR</b>, and click <b>Save OCR &amp; Re-Evaluate AI</b> (or grade manually here).
        </Alert>
      )}

      {isApproved && (
        <Alert severity="success" sx={{ mb: 2, py: 0.5 }}>
          <b>Teacher-Approved Final Marks ({answer.final_marks}/{answer.max_marks}):</b> Authoritative and protected from automatic AI reevaluation.
        </Alert>
      )}

      <Grid container spacing={2} alignItems="flex-start">
        <Grid size={{ xs: 12, sm: 4, md: 3 }}>
          <Box sx={{ p: 1.5, borderRadius: 2, bgcolor: "#F8FAFC", border: "1px solid #E2E8F0", mb: 1.5 }}>
            <Typography variant="caption" color="text.secondary" fontWeight={700}>
              AI SUGGESTED / MAX
            </Typography>
            <Typography variant="h6" fontWeight={800} color="#4F46E5">
              {answer.ai_marks ?? "—"} / {answer.max_marks}
            </Typography>
          </Box>

          <TextField
            label={`Teacher Marks (0 – ${answer.max_marks})`}
            type="number"
            size="small"
            value={teacherMarksDraft}
            onChange={(e) => onTeacherMarksChange(e.target.value)}
            inputProps={{ min: 0, max: answer.max_marks, step: 0.25 }}
            fullWidth
          />
        </Grid>

        <Grid size={{ xs: 12, sm: 8, md: 9 }}>
          <TextField
            label="Teacher Comments & Feedback"
            multiline
            minRows={4}
            size="small"
            value={feedbackDraft}
            onChange={(e) => onFeedbackChange(e.target.value)}
            fullWidth
          />

          <Stack
            direction="row"
            spacing={1.25}
            flexWrap="wrap"
            useFlexGap
            justifyContent="flex-end"
            sx={{ mt: 2 }}
          >
            {answer.status === "OCR Review Required" && (
        <Alert severity="warning" sx={{ mb: 2, py: 0.5 }}>
          <b>OCR Verification Required:</b> AI semantic grading was held because raw OCR was incomplete or triggered a repetition-loop fallback. Inspect the scan above, fix any missing/uncertain words with <b>Correct OCR</b>, and click <b>Save OCR &amp; Re-Evaluate AI</b> (or grade manually here).
        </Alert>
      )}

      {isApproved && (
              <Button
                variant="outlined"
                color="warning"
                startIcon={<ReplayIcon />}
                disabled={saving}
                onClick={onReopen}
                sx={{ textTransform: "none", fontWeight: 600 }}
              >
                Reopen Evaluation
              </Button>
            )}

            <Button
              variant="outlined"
              color="primary"
              startIcon={<SaveIcon />}
              disabled={saving}
              onClick={onSaveReview}
              sx={{ textTransform: "none", fontWeight: 700 }}
            >
              Save Review
            </Button>

            <Button
              variant="contained"
              color="success"
              startIcon={<CheckCircleIcon />}
              disabled={saving || (answer.ai_marks == null && teacherMarksDraft === "")}
              onClick={onApprove}
              sx={{ textTransform: "none", fontWeight: 700 }}
            >
              Approve Answer
            </Button>
          </Stack>
        </Grid>
      </Grid>
    </Paper>
  );
}

export default TeacherMarkingCard;
