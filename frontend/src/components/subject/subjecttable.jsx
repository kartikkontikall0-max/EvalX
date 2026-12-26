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

function SubjectTable({ subjects, onEdit, onDelete }) {
  return (
    <TableContainer component={Paper}>
      <Table>
        <TableHead>
          <TableRow>
            <TableCell><b>Code</b></TableCell>
            <TableCell><b>Subject</b></TableCell>
            <TableCell><b>Department</b></TableCell>
            <TableCell><b>Semester</b></TableCell>
            <TableCell><b>Credits</b></TableCell>
            <TableCell><b>Teacher</b></TableCell>
            <TableCell><b>Type</b></TableCell>
            <TableCell><b>Status</b></TableCell>
            <TableCell align="center">
              <b>Actions</b>
            </TableCell>
          </TableRow>
        </TableHead>

        <TableBody>
          {subjects.map((subject) => (
            <TableRow key={subject.id}>

              <TableCell>
                {subject.subject_code}
              </TableCell>

              <TableCell>
                {subject.subject_name}
              </TableCell>

              <TableCell>
                {subject.department || "-"}
              </TableCell>

              <TableCell>
                {subject.semester || "-"}
              </TableCell>

              <TableCell>
                {subject.credits || "-"}
              </TableCell>

              {/* TEACHER */}
              <TableCell>
                {subject.teacher_name || "-"}
              </TableCell>

              <TableCell>
                {subject.type || "-"}
              </TableCell>

              <TableCell>
                <Chip
                  label={subject.status || "Active"}
                  color={
                    subject.status === "Active"
                      ? "success"
                      : "error"
                  }
                  size="small"
                />
              </TableCell>

              <TableCell align="center">

                <IconButton
                  color="primary"
                  onClick={() => onEdit(subject)}
                >
                  <EditIcon />
                </IconButton>

                <IconButton
                  color="error"
                  onClick={() => onDelete(subject)}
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

export default SubjectTable;