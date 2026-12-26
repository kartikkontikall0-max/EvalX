import { Grid, TextField } from "@mui/material";

function DepartmentForm({ formData, onChange }) {
  return (
    <Grid container spacing={2} sx={{ mt: 1 }}>
      <Grid size={{ xs: 12, sm: 6 }}>
        <TextField
          fullWidth
          label="Department Code"
          name="code"
          value={formData.code}
          onChange={onChange}
        />
      </Grid>

      <Grid size={{ xs: 12, sm: 6 }}>
        <TextField
          fullWidth
          label="Department Name"
          name="name"
          value={formData.name}
          onChange={onChange}
        />
      </Grid>

      <Grid size={{ xs: 12 }}>
        <TextField
          fullWidth
          label="Head of Department"
          name="hod"
          value={formData.hod}
          onChange={onChange}
        />
      </Grid>

      <Grid size={{ xs: 12 }}>
        <TextField
          fullWidth
          multiline
          rows={3}
          label="Description"
          name="description"
          value={formData.description}
          onChange={onChange}
        />
      </Grid>
    </Grid>
  );
}

export default DepartmentForm;