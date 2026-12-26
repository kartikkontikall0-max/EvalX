import { TextField } from "@mui/material";

function StudentSearchBar({ value, onChange }) {
  return (
    <TextField
      fullWidth
      label="Search Student"
      margin="normal"
      value={value}
      onChange={onChange}
    />
  );
}

export default StudentSearchBar;