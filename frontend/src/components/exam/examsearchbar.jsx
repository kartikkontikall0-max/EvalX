import { TextField } from "@mui/material";

function ExamSearchBar({ value, onChange }) {
  return (
    <TextField
      fullWidth
      margin="normal"
      label="Search Exam"
      value={value}
      onChange={onChange}
    />
  );
}

export default ExamSearchBar;