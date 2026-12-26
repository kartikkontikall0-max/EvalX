import { Grid, TextField, MenuItem } from "@mui/material";

function SubjectForm({
  formData,
  onChange,
  departments = [],
  teachers = [],
}) {
  return (
    <Grid container spacing={2} sx={{ mt: 1 }}>

      {/* Subject Code */}
      <Grid size={{ xs: 12, sm: 6 }}>
        <TextField
          fullWidth
          label="Subject Code"
          name="subject_code"
          value={formData.subject_code || ""}
          onChange={onChange}
        />
      </Grid>

      {/* Subject Name */}
      <Grid size={{ xs: 12, sm: 6 }}>
        <TextField
          fullWidth
          label="Subject Name"
          name="subject_name"
          value={formData.subject_name || ""}
          onChange={onChange}
        />
      </Grid>

      {/* Department */}
      <Grid size={{ xs: 12, sm: 6 }}>
        <TextField
          select
          fullWidth
          label="Department"
          name="department_id"
          value={formData.department_id ?? ""}
          onChange={onChange}
        >
          <MenuItem value="">
            Select Department
          </MenuItem>

          {departments.map((dept) => (
            <MenuItem key={dept.id} value={dept.id}>
              {dept.name}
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
          value={formData.semester ?? ""}
          onChange={onChange}
        />
      </Grid>

      {/* Credits */}
      <Grid size={{ xs: 12, sm: 6 }}>
        <TextField
          fullWidth
          type="number"
          label="Credits"
          name="credits"
          value={formData.credits ?? ""}
          onChange={onChange}
        />
      </Grid>

      {/* Teacher */}
      <Grid size={{ xs: 12, sm: 6 }}>
        <TextField
          select
          fullWidth
          label="Teacher"
          name="teacher_id"
          value={formData.teacher_id ?? ""}
          onChange={onChange}
        >
          <MenuItem value="">
            Select Teacher
          </MenuItem>

          {teachers.map((teacher) => (
            <MenuItem
              key={teacher.id}
              value={teacher.id}
            >
              {teacher.full_name}
            </MenuItem>
          ))}
        </TextField>
      </Grid>

      {/* Subject Type */}
      <Grid size={{ xs: 12, sm: 6 }}>
        <TextField
          select
          fullWidth
          label="Subject Type"
          name="type"
          value={formData.type || "Theory"}
          onChange={onChange}
        >
          <MenuItem value="Theory">
            Theory
          </MenuItem>

          <MenuItem value="Lab">
            Lab
          </MenuItem>
        </TextField>
      </Grid>

      {/* Status */}
      <Grid size={{ xs: 12, sm: 6 }}>
        <TextField
          select
          fullWidth
          label="Status"
          name="status"
          value={formData.status || "Active"}
          onChange={onChange}
        >
          <MenuItem value="Active">
            Active
          </MenuItem>

          <MenuItem value="Inactive">
            Inactive
          </MenuItem>
        </TextField>
      </Grid>

    </Grid>
  );
}

export default SubjectForm;