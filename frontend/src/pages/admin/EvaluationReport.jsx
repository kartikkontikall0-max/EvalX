import { useEffect, useState } from "react";
import {
  Box,
  Typography,
  Paper,
  Table,
  TableHead,
  TableBody,
  TableRow,
  TableCell,
  Chip,
  Button,
  CircularProgress,
  Alert,
  Stack,
  IconButton,
  Tooltip,
} from "@mui/material";
import PictureAsPdfIcon from "@mui/icons-material/PictureAsPdf";
import TableChartIcon from "@mui/icons-material/TableChart";
import ArrowBackIcon from "@mui/icons-material/ArrowBack";
import { useNavigate } from "react-router-dom";
import { toast } from "react-toastify";

import studentAnswerSheetService from "../../services/studentAnswerSheetService";
import EvaluationChart from "../../components/charts/evaluationchart";

const API = "http://127.0.0.1:5000";

function EvaluationReport() {
  const navigate = useNavigate();
  const [reports, setReports] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    const loadReports = async () => {
      try {
        setLoading(true);
        const res = await studentAnswerSheetService.getEvaluationReports();
        if (active) setReports(res?.reports || []);
      } catch (err) {
        if (active) {
          setError(
            err.response?.data?.message ||
              err.response?.data?.error ||
              "Unable to load evaluation reports"
          );
        }
      } finally {
        if (active) setLoading(false);
      }
    };
    loadReports();
    return () => {
      active = false;
    };
  }, []);

  const downloadBlob = async (url, filename) => {
    try {
      const token = localStorage.getItem("token");
      const res = await fetch(url, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.message || "Download failed");
      }
      const blob = await res.blob();
      const objUrl = window.URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = objUrl;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.URL.revokeObjectURL(objUrl);
    } catch (err) {
      toast.error(err.message || "Unable to download report");
    }
  };

  return (
    <Box sx={{ p: 3 }}>
      <Stack direction="row" justifyContent="space-between" alignItems="center" sx={{ mb: 3 }}>
        <Typography variant="h4" fontWeight="bold">
          Evaluation Reports
        </Typography>
        <Button
          variant="outlined"
          startIcon={<ArrowBackIcon />}
          onClick={() => navigate("/admin/answer-sheets")}
        >
          Back to Answer Sheets
        </Button>
      </Stack>

      {error && (
        <Alert severity="error" sx={{ mb: 3 }}>
          {error}
        </Alert>
      )}

      {loading ? (
        <Box sx={{ display: "flex", justifyContent: "center", py: 6 }}>
          <CircularProgress />
        </Box>
      ) : (
        <>
          <EvaluationChart reports={reports} />

          <Paper sx={{ width: "100%", overflowX: "auto", borderRadius: 2 }}>
            <Table sx={{ minWidth: 960 }}>
              <TableHead>
                <TableRow>
                  <TableCell><b>Student</b></TableCell>
                  <TableCell><b>USN</b></TableCell>
                  <TableCell><b>Exam</b></TableCell>
                  <TableCell><b>Subject</b></TableCell>
                  <TableCell><b>OCR Conf.</b></TableCell>
                  <TableCell><b>AI Marks</b></TableCell>
                  <TableCell><b>Final Marks</b></TableCell>
                  <TableCell><b>%</b></TableCell>
                  <TableCell><b>Result</b></TableCell>
                  <TableCell><b>Approved</b></TableCell>
                  <TableCell align="center"><b>Export</b></TableCell>
                </TableRow>
              </TableHead>
              <TableBody>
                {reports.length === 0 ? (
                  <TableRow>
                    <TableCell colSpan={11} align="center">
                      No evaluated answer sheets available yet.
                    </TableCell>
                  </TableRow>
                ) : (
                  reports.map((r) => (
                    <TableRow key={r.answer_sheet_id}>
                      <TableCell>{r.student_name || "-"}</TableCell>
                      <TableCell>{r.usn || r.student_id}</TableCell>
                      <TableCell>{r.exam_name || "-"}</TableCell>
                      <TableCell>{r.subject_name || "-"}</TableCell>
                      <TableCell>
                        {r.ocr_confidence != null ? `${r.ocr_confidence.toFixed(1)}%` : "-"}
                      </TableCell>
                      <TableCell>{Number(r.total_ai_marks || 0).toFixed(2)}</TableCell>
                      <TableCell>
                        <b>{Number(r.total_final_marks || 0).toFixed(2)}</b> / {Number(r.total_max_marks || 0).toFixed(0)}
                      </TableCell>
                      <TableCell>{Number(r.percentage || 0).toFixed(1)}%</TableCell>
                      <TableCell>
                        <Chip
                          size="small"
                          label={r.result_status || "Pending"}
                          color={r.result_status === "PASS" ? "success" : "error"}
                        />
                      </TableCell>
                      <TableCell>
                        {r.approved_count || 0} / {r.total_questions || 0}
                      </TableCell>
                      <TableCell align="center">
                        <Tooltip title="Download PDF Report">
                          <IconButton
                            color="primary"
                            onClick={() =>
                              downloadBlob(
                                `${API}/student_report_pdf/${r.student_id}/${r.exam_id}`,
                                `student_${r.student_id}_exam_${r.exam_id}_report.pdf`
                              )
                            }
                          >
                            <PictureAsPdfIcon />
                          </IconButton>
                        </Tooltip>
                        <Tooltip title="Download Excel Report">
                          <IconButton
                            color="success"
                            onClick={() =>
                              downloadBlob(
                                `${API}/student_report_excel/${r.student_id}`,
                                `student_${r.student_id}_report.xlsx`
                              )
                            }
                          >
                            <TableChartIcon />
                          </IconButton>
                        </Tooltip>
                      </TableCell>
                    </TableRow>
                  ))
                )}
              </TableBody>
            </Table>
          </Paper>
        </>
      )}
    </Box>
  );
}

export default EvaluationReport;
