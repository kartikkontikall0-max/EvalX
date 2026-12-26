import { Grid, TextField, MenuItem } from "@mui/material";

function ExamForm({
  formData,
  onChange,
  departments = [],
}) {
  return (
    <Grid container spacing={2} sx={{ mt: 1 }}>

      {/* Exam Code */}
      <Grid size={{ xs: 12, sm: 6 }}>
        <TextField
          fullWidth
          label="Exam Code"
          name="code"
          value={formData.code || ""}
          onChange={onChange}
        />
      </Grid>

      {/* Exam Name */}
      <Grid size={{ xs: 12, sm: 6 }}>
        <TextField
          fullWidth
          label="Exam Name"
          name="name"
          value={formData.name || ""}
          onChange={onChange}
        />
      </Grid>

      {/* Department */}
      <Grid size={{ xs: 12, sm: 6 }}>
        <TextField
          select
          fullWidth
          label="Department"
          name="department"
          value={formData.department || ""}
          onChange={onChange}
        >
          <MenuItem value="">
            Select Department
          </MenuItem>

          {departments.map((department) => (
            <MenuItem
              key={department.id}
              value={department.id}
            >
              {department.name} ({department.code})
            </MenuItem>
          ))}
        </TextField>
      </Grid>

      {/* Semester */}
      <Grid size={{ xs: 12, sm: 6 }}>
        <TextField
          fullWidth
          type="number"
          label="Semester"
          name="semester"
          value={formData.semester || ""}
          onChange={onChange}
        />
      </Grid>

      {/* Total Marks */}
      <Grid size={{ xs: 12, sm: 6 }}>
        <TextField
          fullWidth
          type="number"
          label="Total Marks"
          name="totalMarks"
          value={formData.totalMarks || ""}
          onChange={onChange}
        />
      </Grid>

      {/* Pass Marks */}
      <Grid size={{ xs: 12, sm: 6 }}>
        <TextField
          fullWidth
          type="number"
          label="Pass Marks"
          name="passMarks"
          value={formData.passMarks || ""}
          onChange={onChange}
        />
      </Grid>

      {/* Status */}
      <Grid size={{ xs: 12 }}>
        <TextField
          select
          fullWidth
          label="Status"
          name="status"
          value={formData.status || "Upcoming"}
          onChange={onChange}
        >
          <MenuItem value="Upcoming">
            Upcoming
          </MenuItem>

          <MenuItem value="Ongoing">
            Ongoing
          </MenuItem>

          <MenuItem value="Completed">
            Completed
          </MenuItem>
        </TextField>
      </Grid>

    </Grid>
  );
}

export default ExamForm;