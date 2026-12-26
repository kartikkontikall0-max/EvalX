import {
  Dialog,
  DialogTitle,
  DialogContent,
  DialogActions,
  Button,
} from "@mui/material";

import StudentForm from "./studentform";

function StudentDialog({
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
        {editing ? "Edit Student" : "Add Student"}
      </DialogTitle>

      <DialogContent>
        <StudentForm
          formData={formData}
          onChange={onChange}
          departments={departments}
          editing={editing}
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

export default StudentDialog;