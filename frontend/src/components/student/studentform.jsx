import { Grid, TextField, MenuItem } from "@mui/material";

function StudentForm({
  formData,
  onChange,
  departments = [],
  editing = false,
}) {
  return (
    <Grid container spacing={2} sx={{ mt: 1 }}>

      <Grid size={{ xs: 12, sm: 6 }}>
        <TextField
          fullWidth
          label="USN"
          name="usn"
          value={formData.usn || ""}
          onChange={onChange}
        />
      </Grid>

      <Grid size={{ xs: 12, sm: 6 }}>
        <TextField
          fullWidth
          label="Student Name"
          name="name"
          value={formData.name || ""}
          onChange={onChange}
        />
      </Grid>

      <Grid size={{ xs: 12, sm: 6 }}>
        <TextField
          fullWidth
          label="Email"
          name="email"
          value={formData.email || ""}
          onChange={onChange}
        />
      </Grid>

      <Grid size={{ xs: 12, sm: 6 }}>
        <TextField
          fullWidth
          label="Phone"
          name="phone"
          value={formData.phone || ""}
          onChange={onChange}
        />
      </Grid>

      {!editing && (
        <Grid size={{ xs: 12, sm: 6 }}>
          <TextField
            fullWidth
            required
            type="password"
            label="Password"
            name="password"
            value={formData.password || ""}
            onChange={onChange}
            autoComplete="new-password"
            helperText="Minimum 6 characters required for student login"
          />
        </Grid>
      )}

      <Grid size={{ xs: 12, sm: 6 }}>
        <TextField
          select
          fullWidth
          label="Department"
          name="department"
          value={formData.department || ""}
          onChange={onChange}
        >
          {(departments || []).map((dept) => (
            <MenuItem
              key={dept.id}
              value={dept.id}
            >
              {dept.name}
            </MenuItem>
          ))}
        </TextField>
      </Grid>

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

      <Grid size={{ xs: 12, sm: 6 }}>
        <TextField
          fullWidth
          label="Section"
          name="section"
          value={formData.section || ""}
          onChange={onChange}
        />
      </Grid>

      <Grid size={{ xs: 12, sm: 6 }}>
        <TextField
          fullWidth
          type="number"
          label="Admission Year"
          name="admissionYear"
          value={formData.admissionYear || ""}
          onChange={onChange}
        />
      </Grid>

      <Grid size={{ xs: 12, sm: 6 }}>
        <TextField
          fullWidth
          label="Parent Name"
          name="parentName"
          value={formData.parentName || ""}
          onChange={onChange}
        />
      </Grid>

      <Grid size={{ xs: 12, sm: 6 }}>
        <TextField
          fullWidth
          label="Parent Phone"
          name="parentPhone"
          value={formData.parentPhone || ""}
          onChange={onChange}
        />
      </Grid>

      <Grid size={{ xs: 12 }}>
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

export default StudentForm;