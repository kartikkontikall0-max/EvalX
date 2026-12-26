import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Alert,
  Box,
  Button,
  CircularProgress,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableRow,
  Typography,
} from "@mui/material";
import { toast } from "react-toastify";

import studentAnswerSheetService from "../../services/studentAnswerSheetService";
import StudentQueueHeader from "../../components/evaluation/StudentQueueHeader";
import QuestionNavBar from "../../components/evaluation/QuestionNavBar";
import AnswerComparisonPanels from "../../components/evaluation/AnswerComparisonPanels";
import AIEvaluationPanel from "../../components/evaluation/AIEvaluationPanel";
import TeacherMarkingCard from "../../components/evaluation/TeacherMarkingCard";
import ScanViewerModal from "../../components/evaluation/ScanViewerModal";

function TeacherEvaluation() {
  const [answers, setAnswers] = useState([]);
  const [summary, setSummary] = useState({
    total_answers: 0,
    evaluated_answers: 0,
    approved_answers: 0,
    pending_reviews: 0,
    modified_marks: 0,
    diagrams_count: 0,
    progress_percent: 0,
  });
  const [loading, setLoading] = useState(true);
  const [savingId, setSavingId] = useState(null);

  // Active submission & question
  const [selectedStudentKey, setSelectedStudentKey] = useState("");
  const [selectedAnswerId, setSelectedAnswerId] = useState(null);

  // Queue filters
  const [filterMode, setFilterMode] = useState("all");
  const [searchQuery, setSearchQuery] = useState("");

  // Scan / page / zoom state
  const [pageIndex, setPageIndex] = useState(0);
  const [zoom, setZoom] = useState(1);
  const [scanModalOpen, setScanModalOpen] = useState(false);

  // Draft states for active question (used for dirty tracking)
  const [editingOcr, setEditingOcr] = useState(false);
  const [ocrDraft, setOcrDraft] = useState("");
  const [teacherMarksDraft, setTeacherMarksDraft] = useState("");
  const [feedbackDraft, setFeedbackDraft] = useState("");
  const [diagEdits, setDiagEdits] = useState({});

  // Unsaved-change guard modal
  const [pendingNavAction, setPendingNavAction] = useState(null);

  // Audit log dialog
  const [auditOpen, setAuditOpen] = useState(false);
  const [auditLogs, setAuditLogs] = useState([]);

  const syncDraftsForAnswer = useCallback((ans) => {
    if (!ans) return;
    setEditingOcr(false);
    setOcrDraft(ans.ocr_corrected_text || ans.answer_text || "");
    const initialMarks =
      ans.teacher_marks !== null && ans.teacher_marks !== undefined
        ? ans.teacher_marks
        : ans.ai_marks ?? "";
    setTeacherMarksDraft(String(initialMarks));
    setFeedbackDraft(ans.feedback || ans.ai_explanation || "");
    setZoom(1);

    const pages = ans.pages || [];
    const targetIdx = pages.findIndex((p) => p.page_number === ans.page_number);
    setPageIndex(targetIdx >= 0 ? targetIdx : 0);

    const initDiag = {};
    (ans.diagrams || []).forEach((d) => {
      initDiag[d.id] = {
        marks: d.teacher_marks ?? d.ai_suggested_marks ?? "",
        notes: d.teacher_notes || "",
      };
    });
    setDiagEdits(initDiag);
  }, []);

  // Group filtered answers into one-student submissions: (student_id, exam_id, subject_id)
  const filteredAnswers = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return answers.filter((a) => {
      if (filterMode === "needs_review" && !a.needs_review) return false;
      if (
        filterMode === "pending" &&
        ["Teacher Reviewed", "Teacher Approved"].includes(a.status)
      ) {
        return false;
      }
      if (
        filterMode === "approved" &&
        !["Teacher Reviewed", "Teacher Approved"].includes(a.status)
      ) {
        return false;
      }
      if (filterMode === "diagrams" && (!a.diagrams || a.diagrams.length === 0)) {
        return false;
      }
      if (q) {
        const hay = `${a.student_name || ""} ${a.usn || ""} ${a.subject_name || ""} ${a.exam_name || ""} Q${a.question_number || ""}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [answers, filterMode, searchQuery]);

  const studentSubmissions = useMemo(() => {
    const byKey = new Map();
    filteredAnswers.forEach((ans) => {
      const key = `${ans.student_id}-${ans.exam_id}-${ans.subject_id}`;
      if (!byKey.has(key)) {
        byKey.set(key, {
          key,
          student_id: ans.student_id,
          student_name: ans.student_name,
          usn: ans.usn,
          exam_id: ans.exam_id,
          exam_code: ans.exam_code,
          exam_name: ans.exam_name,
          semester: ans.semester ?? null,
          subject_id: ans.subject_id,
          subject_code: ans.subject_code,
          subject_name: ans.subject_name,
          answers: [],
        });
      }
      byKey.get(key).answers.push(ans);
    });

    // Sort each student's questions cleanly by section & question_number
    for (const sub of byKey.values()) {
      sub.answers.sort((a, b) => {
        const secCmp = String(a.section || "A").localeCompare(String(b.section || "A"));
        if (secCmp !== 0) return secCmp;
        return Number(a.question_number || 0) - Number(b.question_number || 0);
      });
    }
    return Array.from(byKey.values());
  }, [filteredAnswers]);

  const loadWorkspace = useCallback(
    async (preserveAnswerId = null) => {
      try {
        setLoading(true);
        const data = await studentAnswerSheetService.getTeacherWorkspace();
        const list = Array.isArray(data?.answers) ? data.answers : [];
        setAnswers(list);
        if (data?.summary) setSummary(data.summary);

        if (list.length > 0) {
          const targetId = preserveAnswerId ?? selectedAnswerId;
          const matched = (targetId && list.find((a) => a.id === targetId)) || list[0];
          const key = `${matched.student_id}-${matched.exam_id}-${matched.subject_id}`;
          setSelectedStudentKey(key);
          setSelectedAnswerId(matched.id);
          syncDraftsForAnswer(matched);
        } else {
          setSelectedStudentKey("");
          setSelectedAnswerId(null);
        }
      } catch (error) {
        toast.error(
          error.response?.data?.message ||
            error.response?.data?.error ||
            "Unable to load teacher evaluation workspace"
        );
      } finally {
        setLoading(false);
      }
    },
    [selectedAnswerId, syncDraftsForAnswer]
  );

  useEffect(() => {
    let active = true;
    studentAnswerSheetService
      .getTeacherWorkspace()
      .then((data) => {
        if (!active) return;
        const list = Array.isArray(data?.answers) ? data.answers : [];
        setAnswers(list);
        if (data?.summary) setSummary(data.summary);
        if (list.length > 0) {
          const first = list[0];
          setSelectedStudentKey(`${first.student_id}-${first.exam_id}-${first.subject_id}`);
          setSelectedAnswerId(first.id);
          syncDraftsForAnswer(first);
        }
      })
      .catch((error) => {
        if (active) {
          toast.error(
            error.response?.data?.message ||
              error.response?.data?.error ||
              "Unable to load teacher evaluation workspace"
          );
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [syncDraftsForAnswer]);

  const currentStudentIdx = useMemo(() => {
    const idx = studentSubmissions.findIndex((s) => s.key === selectedStudentKey);
    return idx >= 0 ? idx : studentSubmissions.length > 0 ? 0 : -1;
  }, [studentSubmissions, selectedStudentKey]);

  const currentSubmission =
    currentStudentIdx >= 0 ? studentSubmissions[currentStudentIdx] : null;

  const selectedAnswer = useMemo(() => {
    if (!currentSubmission || currentSubmission.answers.length === 0) return null;
    return (
      currentSubmission.answers.find((a) => a.id === selectedAnswerId) ||
      currentSubmission.answers[0]
    );
  }, [currentSubmission, selectedAnswerId]);

  const handleSearchOrFilter = (nextSearch, nextFilter) => {
    setSearchQuery(nextSearch);
    setFilterMode(nextFilter);
    const q = nextSearch.trim().toLowerCase();
    const firstMatch = answers.find((a) => {
      if (nextFilter === "needs_review" && !a.needs_review) return false;
      if (nextFilter === "pending" && ["Teacher Reviewed", "Teacher Approved"].includes(a.status)) return false;
      if (nextFilter === "approved" && !["Teacher Reviewed", "Teacher Approved"].includes(a.status)) return false;
      if (nextFilter === "diagrams" && (!a.diagrams || a.diagrams.length === 0)) return false;
      if (q) {
        const hay = `${a.student_name || ""} ${a.usn || ""} ${a.subject_name || ""} ${a.exam_name || ""} Q${a.question_number || ""}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
    if (firstMatch) {
      setSelectedStudentKey(`${firstMatch.student_id}-${firstMatch.exam_id}-${firstMatch.subject_id}`);
      setSelectedAnswerId(firstMatch.id);
      syncDraftsForAnswer(firstMatch);
    }
  };

  const isDirty = useMemo(() => {
    if (!selectedAnswer) return false;
    const savedOcr = selectedAnswer.ocr_corrected_text || selectedAnswer.answer_text || "";
    const savedMarks = String(
      selectedAnswer.teacher_marks !== null && selectedAnswer.teacher_marks !== undefined
        ? selectedAnswer.teacher_marks
        : selectedAnswer.ai_marks ?? ""
    );
    const savedFeedback = selectedAnswer.feedback || selectedAnswer.ai_explanation || "";
    return (
      (editingOcr && ocrDraft !== savedOcr) ||
      teacherMarksDraft !== savedMarks ||
      feedbackDraft !== savedFeedback
    );
  }, [selectedAnswer, editingOcr, ocrDraft, teacherMarksDraft, feedbackDraft]);

  const executeNav = useCallback(
    (nav) => {
      if (!nav) return;
      if (nav.type === "question") {
        const ans = currentSubmission?.answers.find((a) => a.id === nav.answerId);
        if (ans) {
          setSelectedAnswerId(ans.id);
          syncDraftsForAnswer(ans);
        }
      } else if (nav.type === "student") {
        const sub = studentSubmissions.find((s) => s.key === nav.studentKey);
        if (sub && sub.answers.length > 0) {
          setSelectedStudentKey(sub.key);
          setSelectedAnswerId(sub.answers[0].id);
          syncDraftsForAnswer(sub.answers[0]);
        }
      }
    },
    [currentSubmission, studentSubmissions, syncDraftsForAnswer]
  );

  const guardedNavigate = (nav) => {
    if (isDirty) {
      setPendingNavAction(nav);
    } else {
      executeNav(nav);
    }
  };

  const isApproved =
    selectedAnswer?.status === "Teacher Reviewed" ||
    selectedAnswer?.status === "Teacher Approved";

  const handleSaveOcr = async (reEvaluate = true) => {
    if (!selectedAnswer) return;
    if (!ocrDraft.trim()) {
      toast.error("Corrected OCR text cannot be empty");
      return;
    }
    try {
      setSavingId(selectedAnswer.id);
      const res = await studentAnswerSheetService.correctOCRText(
        selectedAnswer.id,
        ocrDraft.trim(),
        reEvaluate
      );
      if (res.success) {
        toast.success(reEvaluate ? "OCR corrected and AI re-evaluated" : "OCR text saved");
        setEditingOcr(false);
        await loadWorkspace(selectedAnswer.id);
      }
    } catch (error) {
      toast.error(error.response?.data?.message || "Failed to save OCR correction");
    } finally {
      setSavingId(null);
    }
  };

  const handleReviewAction = async (action) => {
    if (!selectedAnswer) return false;
    if (action !== "reopen") {
      if (action === "modify" || teacherMarksDraft !== "") {
        const num = Number(teacherMarksDraft);
        if (
          teacherMarksDraft === "" ||
          Number.isNaN(num) ||
          num < 0 ||
          num > Number(selectedAnswer.max_marks)
        ) {
          toast.error(`Please enter valid marks between 0 and ${selectedAnswer.max_marks}`);
          return false;
        }
      }
    }

    try {
      setSavingId(selectedAnswer.id);
      const payload =
        action === "reopen"
          ? { action: "reopen", feedback: feedbackDraft }
          : action === "approve"
            ? {
                action: "approve",
                ...(teacherMarksDraft !== "" ? { teacher_marks: Number(teacherMarksDraft) } : {}),
                feedback: feedbackDraft,
                allow_update: true,
              }
            : {
                action: "modify",
                teacher_marks: Number(teacherMarksDraft),
                feedback: feedbackDraft,
                allow_update: true,
              };

      const res = await studentAnswerSheetService.teacherReview(selectedAnswer.id, payload);
      if (res.success) {
        toast.success(res.message || "Evaluation saved");
        await loadWorkspace(selectedAnswer.id);
        return true;
      }
      return false;
    } catch (error) {
      toast.error(error.response?.data?.message || "Unable to save evaluation");
      return false;
    } finally {
      setSavingId(null);
    }
  };

  const handleDiagEditChange = (diagramId, field, value) => {
    setDiagEdits((prev) => ({
      ...prev,
      [diagramId]: { ...prev[diagramId], [field]: value },
    }));
  };

  const handleSaveDiagramReview = async (diagramId) => {
    const edit = diagEdits[diagramId];
    if (!edit) return;
    try {
      setSavingId(selectedAnswer?.id);
      const res = await studentAnswerSheetService.reviewDiagram(diagramId, {
        teacher_marks: edit.marks === "" ? null : Number(edit.marks),
        teacher_notes: edit.notes,
      });
      if (res.success) {
        toast.success("Diagram review saved");
        await loadWorkspace(selectedAnswer?.id);
      }
    } catch (error) {
      toast.error(error.response?.data?.message || "Failed to save diagram review");
    } finally {
      setSavingId(null);
    }
  };

  const openAuditLog = async () => {
    if (!selectedAnswer) return;
    try {
      const res = await studentAnswerSheetService.getAuditLog(selectedAnswer.id);
      setAuditLogs(res?.audit_logs || []);
      setAuditOpen(true);
    } catch {
      toast.error("Unable to load mark audit history");
    }
  };

  return (
    <Box
      sx={{
        bgcolor: "#F8FAFC",
        minHeight: "calc(100vh - 96px)",
        width: "100%",
        maxWidth: "100%",
        minWidth: 0,
        boxSizing: "border-box",
      }}
    >
      <StudentQueueHeader
        summary={summary}
        studentSubmissions={studentSubmissions}
        currentStudentIdx={currentStudentIdx}
        currentSubmission={currentSubmission}
        searchQuery={searchQuery}
        onSearchChange={(val) => handleSearchOrFilter(val, filterMode)}
        filterMode={filterMode}
        onFilterChange={(val) => handleSearchOrFilter(searchQuery, val)}
        onSelectStudentKey={(key) => guardedNavigate({ type: "student", studentKey: key })}
        onPrevStudent={() => {
          if (currentStudentIdx > 0) {
            guardedNavigate({
              type: "student",
              studentKey: studentSubmissions[currentStudentIdx - 1].key,
            });
          }
        }}
        onNextStudent={() => {
          if (currentStudentIdx >= 0 && currentStudentIdx < studentSubmissions.length - 1) {
            guardedNavigate({
              type: "student",
              studentKey: studentSubmissions[currentStudentIdx + 1].key,
            });
          }
        }}
        onRefresh={() => loadWorkspace(selectedAnswer?.id)}
        loading={loading}
      />

      {loading ? (
        <Box sx={{ display: "flex", justifyContent: "center", py: 10 }}>
          <CircularProgress />
        </Box>
      ) : !currentSubmission || !selectedAnswer ? (
        <Alert severity="info">
          No student answer submissions match your current search or filter criteria.
        </Alert>
      ) : (
        <>
          <QuestionNavBar
            questions={currentSubmission.answers}
            selectedAnswerId={selectedAnswer.id}
            onSelectQuestion={(ansId) => guardedNavigate({ type: "question", answerId: ansId })}
          />

          <AnswerComparisonPanels
            answer={selectedAnswer}
            ocrDraft={ocrDraft}
            onOcrDraftChange={setOcrDraft}
            editingOcr={editingOcr}
            onToggleEditingOcr={setEditingOcr}
            onSaveOcr={handleSaveOcr}
            saving={savingId === selectedAnswer.id}
            isApproved={isApproved}
            pageIndex={pageIndex}
            onPageChange={setPageIndex}
            zoom={zoom}
            onZoomChange={setZoom}
            onOpenFullScan={() => setScanModalOpen(true)}
          />

          <AIEvaluationPanel
            answer={selectedAnswer}
            diagEdits={diagEdits}
            onDiagEditChange={handleDiagEditChange}
            onSaveDiagramReview={handleSaveDiagramReview}
            saving={savingId === selectedAnswer.id}
          />

          <TeacherMarkingCard
            answer={selectedAnswer}
            teacherMarksDraft={teacherMarksDraft}
            onTeacherMarksChange={setTeacherMarksDraft}
            feedbackDraft={feedbackDraft}
            onFeedbackChange={setFeedbackDraft}
            onSaveReview={() => handleReviewAction("modify")}
            onApprove={() => handleReviewAction("approve")}
            onReopen={() => handleReviewAction("reopen")}
            onOpenAuditLog={openAuditLog}
            isApproved={isApproved}
            isDirty={isDirty}
            saving={savingId === selectedAnswer.id}
          />

          <ScanViewerModal
            open={scanModalOpen}
            onClose={() => setScanModalOpen(false)}
            pages={selectedAnswer.pages}
            pageIndex={pageIndex}
            onPageChange={setPageIndex}
            fallbackFilePath={selectedAnswer.answer_sheet_file_path}
            zoom={zoom}
            onZoomChange={setZoom}
            flaggedRegions={selectedAnswer.ocr_flagged_regions}
            diagrams={selectedAnswer.diagrams}
            studentName={currentSubmission.student_name}
            questionLabel={`Q${selectedAnswer.question_number} (${selectedAnswer.subject_name})`}
          />
        </>
      )}

      {/* Unsaved Changes Confirmation Dialog */}
      <Dialog open={Boolean(pendingNavAction)} onClose={() => setPendingNavAction(null)}>
        <DialogTitle>Unsaved Review Changes</DialogTitle>
        <DialogContent>
          <Typography variant="body2">
            You have unsaved mark, comment, or OCR changes for this question. Would you like to save your review before switching?
          </Typography>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setPendingNavAction(null)} sx={{ textTransform: "none" }}>
            Cancel
          </Button>
          <Button
            color="warning"
            onClick={() => {
              const target = pendingNavAction;
              setPendingNavAction(null);
              executeNav(target);
            }}
            sx={{ textTransform: "none" }}
          >
            Discard Changes
          </Button>
          <Button
            variant="contained"
            onClick={async () => {
              const target = pendingNavAction;
              const ok = await handleReviewAction("modify");
              if (ok) {
                setPendingNavAction(null);
                executeNav(target);
              }
            }}
            sx={{ textTransform: "none" }}
          >
            Save & Continue
          </Button>
        </DialogActions>
      </Dialog>

      {/* Mark Audit Trail Dialog */}
      <Dialog open={auditOpen} onClose={() => setAuditOpen(false)} maxWidth="md" fullWidth>
        <DialogTitle>Mark Change Audit Trail</DialogTitle>
        <DialogContent>
          {auditLogs.length === 0 ? (
            <Typography variant="body2" color="text.secondary">
              No mark changes recorded yet.
            </Typography>
          ) : (
            <Box sx={{ width: "100%", overflowX: "auto" }}>
              <Table size="small">
                <TableHead>
                  <TableRow>
                    <TableCell><b>Time</b></TableCell>
                    <TableCell><b>Actor</b></TableCell>
                    <TableCell><b>Action</b></TableCell>
                    <TableCell><b>Final Marks</b></TableCell>
                    <TableCell><b>Status</b></TableCell>
                    <TableCell><b>Comment</b></TableCell>
                  </TableRow>
                </TableHead>
                <TableBody>
                  {auditLogs.map((log) => (
                    <TableRow key={log.id}>
                      <TableCell>{log.created_at}</TableCell>
                      <TableCell>{log.actor_name || log.changed_by_role || "system"}</TableCell>
                      <TableCell>{log.action}</TableCell>
                      <TableCell>
                        {log.old_final_marks ?? "-"} → <b>{log.new_final_marks ?? "-"}</b>
                      </TableCell>
                      <TableCell>
                        {log.old_status} → {log.new_status}
                      </TableCell>
                      <TableCell>{log.comment || "-"}</TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </Box>
          )}
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setAuditOpen(false)} sx={{ textTransform: "none" }}>
            Close
          </Button>
        </DialogActions>
      </Dialog>
    </Box>
  );
}

export default TeacherEvaluation;
