import {
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  Paper,
  IconButton,
  Chip,
} from "@mui/material";

import EditIcon from "@mui/icons-material/Edit";
import DeleteIcon from "@mui/icons-material/Delete";

function StudentTable({ students, onEdit, onDelete }) {
  return (
    <TableContainer component={Paper}>
      <Table>
        <TableHead>
          <TableRow>
            <TableCell><b>USN</b></TableCell>
            <TableCell><b>Name</b></TableCell>
            <TableCell><b>Department</b></TableCell>
            <TableCell><b>Semester</b></TableCell>
            <TableCell><b>Section</b></TableCell>
            <TableCell><b>Admission Year</b></TableCell>
            <TableCell><b>Status</b></TableCell>
            <TableCell align="center"><b>Actions</b></TableCell>
          </TableRow>
        </TableHead>

        <TableBody>
          {students.map((student) => (
            <TableRow key={student.id}>
              <TableCell>{student.usn}</TableCell>

              <TableCell>{student.full_name}</TableCell>

              <TableCell>{student.department}</TableCell>

              <TableCell>{student.semester}</TableCell>

              <TableCell>{student.section}</TableCell>

              <TableCell>{student.admission_year || "-"}</TableCell>

              <TableCell>
                <Chip
                  label={student.status}
                  color={
                    student.status === "Active"
                      ? "success"
                      : "error"
                  }
                  size="small"
                />
              </TableCell>

              <TableCell align="center">
                <IconButton
                  color="primary"
                  onClick={() => onEdit(student)}
                >
                  <EditIcon />
                </IconButton>

                <IconButton
                  color="error"
                  onClick={() => onDelete(student)}
                >
                  <DeleteIcon />
                </IconButton>
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </TableContainer>
  );
}

export default StudentTable;