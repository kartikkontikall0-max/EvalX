import {
  Dialog,
  DialogTitle,
  DialogContent,
  DialogActions,
  Button,
} from "@mui/material";

import ExamForm from "./examform";

function ExamDialog({
  open,
  onClose,
  formData,
  onChange,
  onSave,
  editing,
  departments,
}) {
  return (
    <Dialog
      open={open}
      onClose={onClose}
      maxWidth="md"
      fullWidth
    >
      <DialogTitle>
        {editing ? "Edit Exam" : "Add Exam"}
      </DialogTitle>

      <DialogContent>
        <ExamForm
          formData={formData}
          onChange={onChange}
          departments={departments}
        />
      </DialogContent>

      <DialogActions>
        <Button onClick={onClose}>
          Cancel
        </Button>

        <Button
          variant="contained"
          onClick={onSave}
        >
          Save
        </Button>
      </DialogActions>
    </Dialog>
  );
}

export default ExamDialog;