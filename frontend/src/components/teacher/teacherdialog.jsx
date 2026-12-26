import {
  Dialog,
  DialogTitle,
  DialogContent,
  DialogActions,
  Button,
} from "@mui/material";

import TeacherForm from "./teacherform";

function TeacherDialog({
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
        {editing ? "Edit Teacher" : "Add Teacher"}
      </DialogTitle>

      <DialogContent>
        <TeacherForm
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

export default TeacherDialog;