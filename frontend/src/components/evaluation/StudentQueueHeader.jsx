import {
  Box,
  Button,
  Chip,
  Grid,
  LinearProgress,
  MenuItem,
  Paper,
  Stack,
  TextField,
  Typography,
} from "@mui/material";
import NavigateBeforeIcon from "@mui/icons-material/NavigateBefore";
import NavigateNextIcon from "@mui/icons-material/NavigateNext";
import RefreshIcon from "@mui/icons-material/Refresh";

function formatStudentStatus(answers) {
  if (!answers || answers.length === 0) return { label: "Pending", color: "default" };
  const approved = answers.filter(
    (a) => a.status === "Teacher Approved" || a.status === "Teacher Reviewed"
  ).length;
  if (approved === answers.length) return { label: "Approved", color: "success" };
  if (approved > 0) return { label: `Partially Reviewed (${approved}/${answers.length})`, color: "info" };
  const aiDone = answers.filter((a) => a.status === "AI Evaluated").length;
  if (aiDone > 0) return { label: "AI Evaluated", color: "warning" };
  return { label: "Pending Review", color: "default" };
}

function StudentQueueHeader({
  summary,
  studentSubmissions,
  currentStudentIdx,
  currentSubmission,
  searchQuery,
  onSearchChange,
  filterMode,
  onFilterChange,
  onSelectStudentKey,
  onPrevStudent,
  onNextStudent,
  onRefresh,
  loading,
}) {
  const statusInfo = formatStudentStatus(currentSubmission?.answers);
  const progressPct = Math.min(100, Number(summary?.progress_percent || 0));

  return (
    <Stack spacing={2} sx={{ mb: 2.5, width: "100%", maxWidth: "100%", minWidth: 0 }}>
      {/* Title + Compact Action Row */}
      <Stack
        direction={{ xs: "column", sm: "row" }}
        justifyContent="space-between"
        alignItems={{ xs: "flex-start", sm: "center" }}
        spacing={1.5}
        sx={{ minWidth: 0 }}
      >
        <Box sx={{ minWidth: 0 }}>
          <Typography variant="h5" fontWeight={800} color="#0F172A">
            Teacher Evaluation & Approval Studio
          </Typography>
          <Typography variant="body2" color="text.secondary">
            Review one student at a time, compare model and handwritten answers side by side, and approve final marks.
          </Typography>
        </Box>
        <Button
          variant="outlined"
          size="small"
          startIcon={<RefreshIcon />}
          onClick={onRefresh}
          disabled={loading}
          sx={{ borderColor: "#CBD5E1", color: "#334155", bgcolor: "#FFFFFF", textTransform: "none", fontWeight: 600 }}
        >
          Refresh
        </Button>
      </Stack>

      {/* Compact Top Summary Strip */}
      <Paper
        elevation={0}
        sx={{
          px: 2.5,
          py: 1.5,
          borderRadius: 2.5,
          border: "1px solid #E2E8F0",
          bgcolor: "#FFFFFF",
        }}
      >
        <Grid container spacing={2} alignItems="center">
          <Grid size={{ xs: 12, lg: 8 }}>
            <Stack direction="row" flexWrap="wrap" gap={2.5} alignItems="center">
              <Box>
                <Typography variant="caption" color="text.secondary" fontWeight={600}>
                  STUDENTS
                </Typography>
                <Typography variant="subtitle1" fontWeight={800} color="#0F172A">
                  {studentSubmissions.length}
                </Typography>
              </Box>
              <Box>
                <Typography variant="caption" color="text.secondary" fontWeight={600}>
                  ANSWERS
                </Typography>
                <Typography variant="subtitle1" fontWeight={800} color="#0F172A">
                  {summary?.total_answers ?? 0}
                </Typography>
              </Box>
              <Box>
                <Typography variant="caption" color="text.secondary" fontWeight={600}>
                  AI EVALUATED
                </Typography>
                <Typography variant="subtitle1" fontWeight={800} color="#4F46E5">
                  {summary?.evaluated_answers ?? 0}
                </Typography>
              </Box>
              <Box>
                <Typography variant="caption" color="text.secondary" fontWeight={600}>
                  PENDING REVIEW
                </Typography>
                <Typography variant="subtitle1" fontWeight={800} color="#D97706">
                  {summary?.pending_reviews ?? 0}
                </Typography>
              </Box>
              <Box>
                <Typography variant="caption" color="text.secondary" fontWeight={600}>
                  APPROVED
                </Typography>
                <Typography variant="subtitle1" fontWeight={800} color="#15803D">
                  {summary?.approved_answers ?? 0}
                </Typography>
              </Box>
            </Stack>
          </Grid>

          <Grid size={{ xs: 12, lg: 4 }}>
            <Stack spacing={0.5}>
              <Stack direction="row" justifyContent="space-between" alignItems="center">
                <Typography variant="caption" fontWeight={700} color="#475569">
                  REVIEW PROGRESS
                </Typography>
                <Typography variant="caption" fontWeight={700} color="#0F172A">
                  {progressPct}% ({summary?.approved_answers ?? 0}/{summary?.total_answers ?? 0})
                </Typography>
              </Stack>
              <LinearProgress
                variant="determinate"
                value={progressPct}
                sx={{
                  height: 7,
                  borderRadius: 4,
                  bgcolor: "#E2E8F0",
                  "& .MuiLinearProgress-bar": { bgcolor: "#16A34A", borderRadius: 4 },
                }}
              />
            </Stack>
          </Grid>
        </Grid>
      </Paper>

      {/* Filter + One-Student Queue Navigator */}
      <Paper
        elevation={0}
        sx={{
          p: { xs: 1.5, sm: 2 },
          borderRadius: 2.5,
          border: "1px solid #E2E8F0",
          bgcolor: "#FFFFFF",
          width: "100%",
          maxWidth: "100%",
          minWidth: 0,
        }}
      >
        <Grid container spacing={1.5} alignItems="center">
          <Grid size={{ xs: 12, sm: 6, lg: 3 }} sx={{ minWidth: 0 }}>
            <TextField
              fullWidth
              size="small"
              label="Search student, USN, or subject"
              value={searchQuery}
              onChange={(e) => onSearchChange(e.target.value)}
            />
          </Grid>
          <Grid size={{ xs: 12, sm: 6, lg: 2.5 }} sx={{ minWidth: 0 }}>
            <TextField
              select
              fullWidth
              size="small"
              label="Queue Filter"
              value={filterMode}
              onChange={(e) => onFilterChange(e.target.value)}
            >
              <MenuItem value="all">All Submissions</MenuItem>
              <MenuItem value="pending">Pending Teacher Approval</MenuItem>
              <MenuItem value="needs_review">Flagged / Low Confidence</MenuItem>
              <MenuItem value="diagrams">With Diagrams</MenuItem>
              <MenuItem value="approved">Approved Only</MenuItem>
            </TextField>
          </Grid>
          <Grid size={{ xs: 12, sm: 8, lg: 4 }} sx={{ minWidth: 0 }}>
            <TextField
              select
              fullWidth
              size="small"
              label="Select Student Submission"
              value={currentSubmission?.key || ""}
              onChange={(e) => onSelectStudentKey(e.target.value)}
              disabled={studentSubmissions.length === 0}
              sx={{
                "& .MuiSelect-select": {
                  overflow: "hidden",
                  textOverflow: "ellipsis",
                  whiteSpace: "nowrap",
                  display: "block",
                },
              }}
            >
              {studentSubmissions.map((sub, idx) => {
                const st = formatStudentStatus(sub.answers);
                return (
                  <MenuItem key={sub.key} value={sub.key} sx={{ whiteSpace: "normal" }}>
                    {idx + 1}. {sub.student_name} ({sub.usn || `ID ${sub.student_id}`}) — {sub.subject_name} [{st.label}]
                  </MenuItem>
                );
              })}
            </TextField>
          </Grid>
          <Grid size={{ xs: 12, sm: 4, lg: 2.5 }} sx={{ minWidth: 0 }}>
            <Stack direction="row" spacing={1} justifyContent={{ xs: "stretch", sm: "flex-end" }} sx={{ width: "100%" }}>
              <Button
                variant="outlined"
                size="small"
                startIcon={<NavigateBeforeIcon />}
                onClick={onPrevStudent}
                disabled={currentStudentIdx <= 0}
                sx={{ textTransform: "none", flex: 1, minWidth: 0, px: 1.25 }}
              >
                Prev
              </Button>
              <Button
                variant="outlined"
                size="small"
                endIcon={<NavigateNextIcon />}
                onClick={onNextStudent}
                disabled={currentStudentIdx < 0 || currentStudentIdx >= studentSubmissions.length - 1}
                sx={{ textTransform: "none", flex: 1, minWidth: 0, px: 1.25 }}
              >
                Next
              </Button>
            </Stack>
          </Grid>
        </Grid>

        {/* Active Student Metadata Banner */}
        {currentSubmission && (
          <Box
            sx={{
              mt: 1.75,
              pt: 1.5,
              borderTop: "1px solid #F1F5F9",
              display: "flex",
              flexWrap: "wrap",
              alignItems: "center",
              justifyContent: "space-between",
              gap: 1.5,
            }}
          >
            <Stack direction="row" flexWrap="wrap" gap={2} alignItems="center">
              <Box>
                <Typography variant="subtitle1" fontWeight={700} color="#0F172A">
                  {currentSubmission.student_name}
                </Typography>
                <Typography variant="caption" color="text.secondary">
                  USN / ID: <b>{currentSubmission.usn || currentSubmission.student_id}</b>
                </Typography>
              </Box>
              <Chip
                size="small"
                label={`${currentSubmission.exam_name}${currentSubmission.exam_code ? ` (${currentSubmission.exam_code})` : ""}`}
                sx={{ bgcolor: "#F1F5F9", fontWeight: 600 }}
              />
              <Chip
                size="small"
                label={`${currentSubmission.subject_name}${currentSubmission.subject_code ? ` (${currentSubmission.subject_code})` : ""}`}
                sx={{ bgcolor: "#EEF2FF", color: "#3730A3", fontWeight: 600 }}
              />
              {currentSubmission.semester != null && (
                <Chip
                  size="small"
                  label={`Semester ${currentSubmission.semester}`}
                  variant="outlined"
                />
              )}
              <Chip size="small" label={statusInfo.label} color={statusInfo.color} />
            </Stack>

            <Typography variant="caption" fontWeight={700} color="#475569">
              Student {currentStudentIdx + 1} of {studentSubmissions.length} • {currentSubmission.answers.length} Question(s)
            </Typography>
          </Box>
        )}
      </Paper>
    </Stack>
  );
}

export default StudentQueueHeader;
