import { Box, Button, Paper, Stack, Typography } from "@mui/material";

function getQuestionStatusMeta(status) {
  if (status === "Teacher Approved") {
    return { label: "Approved", chipColor: "success", dotColor: "#16A34A" };
  }
  if (status === "Teacher Reviewed") {
    return { label: "Teacher Reviewed", chipColor: "success", dotColor: "#0EA5E9" };
  }
  if (status === "AI Evaluated") {
    return { label: "AI Evaluated", chipColor: "warning", dotColor: "#D97706" };
  }
  if (status === "OCR Review Required") {
    return { label: "OCR Review", chipColor: "warning", dotColor: "#EA580C" };
  }
  if (status === "Unanswered") {
    return { label: "Unanswered", chipColor: "error", dotColor: "#DC2626" };
  }
  return { label: "Pending Review", chipColor: "default", dotColor: "#64748B" };
}

function QuestionNavBar({ questions, selectedAnswerId, onSelectQuestion }) {
  if (!questions || questions.length === 0) return null;

  return (
    <Paper
      elevation={0}
      sx={{
        px: 2,
        py: 1.25,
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
        direction="row"
        alignItems="center"
        justifyContent="space-between"
        flexWrap="wrap"
        gap={1.5}
      >
        <Stack direction="row" flexWrap="wrap" gap={1} alignItems="center">
          <Typography variant="caption" fontWeight={700} color="#475569" sx={{ mr: 0.5 }}>
            QUESTIONS:
          </Typography>
          {questions.map((ans) => {
            const active = ans.id === selectedAnswerId;
            const meta = getQuestionStatusMeta(ans.status);
            const marksText =
              ans.final_marks != null
                ? `${ans.final_marks}/${ans.max_marks}`
                : ans.ai_marks != null
                  ? `${ans.ai_marks}/${ans.max_marks}`
                  : `-/${ans.max_marks}`;

            return (
              <Button
                key={ans.id}
                variant={active ? "contained" : "outlined"}
                size="small"
                onClick={() => onSelectQuestion(ans.id)}
                sx={{
                  textTransform: "none",
                  borderRadius: 2,
                  px: 1.5,
                  py: 0.6,
                  fontWeight: 700,
                  bgcolor: active ? "#1E293B" : "#FFFFFF",
                  color: active ? "#FFFFFF" : "#1E293B",
                  borderColor: active ? "#1E293B" : "#CBD5E1",
                  "&:hover": {
                    bgcolor: active ? "#0F172A" : "#F8FAFC",
                    borderColor: "#94A3B8",
                  },
                }}
              >
                <Box
                  component="span"
                  sx={{
                    width: 8,
                    height: 8,
                    borderRadius: "50%",
                    bgcolor: meta.dotColor,
                    mr: 1,
                    display: "inline-block",
                  }}
                />
                Q{ans.question_number}
                <Typography
                  component="span"
                  variant="caption"
                  sx={{ ml: 0.85, opacity: active ? 0.9 : 0.75, fontWeight: 600 }}
                >
                  ({marksText})
                </Typography>
              </Button>
            );
          })}
        </Stack>

        <Stack direction="row" spacing={1.5} alignItems="center" flexWrap="wrap">
          {[
            { label: "AI Evaluated", color: "#D97706" },
            { label: "Teacher Reviewed", color: "#0EA5E9" },
            { label: "Approved", color: "#16A34A" },
            { label: "OCR Review", color: "#EA580C" },
            { label: "Pending Review", color: "#64748B" },
            { label: "Unanswered", color: "#DC2626" },
          ].map((legend) => (
            <Stack key={legend.label} direction="row" spacing={0.5} alignItems="center">
              <Box sx={{ width: 8, height: 8, borderRadius: "50%", bgcolor: legend.color }} />
              <Typography variant="caption" color="text.secondary">
                {legend.label}
              </Typography>
            </Stack>
          ))}
        </Stack>
      </Stack>
    </Paper>
  );
}

export default QuestionNavBar;
