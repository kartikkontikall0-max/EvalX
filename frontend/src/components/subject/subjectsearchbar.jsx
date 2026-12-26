import { TextField } from "@mui/material";

function SubjectSearchBar({ value, onChange }) {
  return (
    <TextField
      fullWidth
      label="Search Subject"
      margin="normal"
      value={value}
      onChange={onChange}
    />
  );
}

export default SubjectSearchBar;