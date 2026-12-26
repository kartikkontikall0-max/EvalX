import {
  Dialog,
  DialogTitle,
  DialogContent,
  DialogActions,
  Button,
} from "@mui/material";

import SubjectForm from "./subjectform";

function SubjectDialog({
  open,
  onClose,
  formData,
  onChange,
  onSave,
  editing,
  departments,
  teachers,
}) {
  return (
    <Dialog
      open={open}
      onClose={onClose}
      maxWidth="md"
      fullWidth
    >
      <DialogTitle>
        {editing ? "Edit Subject" : "Add Subject"}
      </DialogTitle>

      <DialogContent>
        <SubjectForm
          formData={formData}
          onChange={onChange}
          departments={departments}
          teachers={teachers}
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

export default SubjectDialog;