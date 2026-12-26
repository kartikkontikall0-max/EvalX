import { TextField } from "@mui/material";

function SearchBar({ value, onChange }) {
  return (
    <TextField
      fullWidth
      label="Search Department"
      margin="normal"
      value={value}
      onChange={onChange}
    />
  );
}

export default SearchBar;