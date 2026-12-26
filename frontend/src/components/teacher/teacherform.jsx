import {
  Grid,
  TextField,
  MenuItem,
} from "@mui/material";

function TeacherForm({
  formData,
  onChange,
  departments = [],
}) {
  return (
    <Grid container spacing={2} sx={{ mt: 1 }}>

      <Grid size={{ xs: 12, sm: 6 }}>
        <TextField
          fullWidth
          label="Teacher ID"
          name="teacher_id"
          value={formData.teacher_id}
          onChange={onChange}
        />
      </Grid>

      <Grid size={{ xs: 12, sm: 6 }}>
        <TextField
          fullWidth
          label="Teacher Name"
          name="full_name"
          value={formData.full_name}
          onChange={onChange}
        />
      </Grid>

      <Grid size={{ xs: 12, sm: 6 }}>
        <TextField
          fullWidth
          label="Email"
          name="email"
          value={formData.email}
          onChange={onChange}
        />
      </Grid>

      <Grid size={{ xs: 12, sm: 6 }}>
        <TextField
          fullWidth
          label="Phone"
          name="phone"
          value={formData.phone}
          onChange={onChange}
        />
      </Grid>

      <Grid size={{ xs: 12, sm: 6 }}>
        <TextField
          select
          fullWidth
          label="Department"
          name="department"
          value={formData.department}
          onChange={onChange}
        >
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

      <Grid size={{ xs: 12, sm: 6 }}>
        <TextField
          fullWidth
          label="Designation"
          name="designation"
          value={formData.designation}
          onChange={onChange}
        />
      </Grid>

      <Grid size={{ xs: 12, sm: 6 }}>
        <TextField
          fullWidth
          label="Qualification"
          name="qualification"
          value={formData.qualification}
          onChange={onChange}
        />
      </Grid>

      <Grid size={{ xs: 12, sm: 6 }}>
        <TextField
          fullWidth
          label="Experience"
          name="experience"
          type="number"
          value={formData.experience}
          onChange={onChange}
        />
      </Grid>

      <Grid size={{ xs: 12 }}>
        <TextField
          fullWidth
          label="Subjects"
          name="subjects"
          value={formData.subjects}
          onChange={onChange}
        />
      </Grid>

      <Grid size={{ xs: 12 }}>
        <TextField
          select
          fullWidth
          label="Status"
          name="status"
          value={formData.status}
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

export default TeacherForm;