import { TextField } from "@mui/material";

function TeacherSearchBar({ value, onChange }) {
  return (
    <TextField
      fullWidth
      label="Search Teacher"
      margin="normal"
      value={value}
      onChange={onChange}
    />
  );
}

export default TeacherSearchBar;