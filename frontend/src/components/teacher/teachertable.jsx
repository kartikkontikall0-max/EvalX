import {
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  Paper,
  IconButton,
} from "@mui/material";

import EditIcon from "@mui/icons-material/Edit";
import DeleteIcon from "@mui/icons-material/Delete";

function TeacherTable({ teachers, onEdit, onDelete }) {
  return (
    <TableContainer component={Paper}>
      <Table>
        <TableHead>
          <TableRow>

            <TableCell>
              <b>Teacher ID</b>
            </TableCell>

            <TableCell>
              <b>Name</b>
            </TableCell>

            <TableCell>
              <b>Department</b>
            </TableCell>

            <TableCell>
              <b>Designation</b>
            </TableCell>

            <TableCell>
              <b>Experience</b>
            </TableCell>

            <TableCell>
              <b>Subjects</b>
            </TableCell>

            <TableCell align="center">
              <b>Actions</b>
            </TableCell>

          </TableRow>
        </TableHead>

        <TableBody>

          {teachers.map((teacher) => (

            <TableRow key={teacher.id}>

              <TableCell>
                {teacher.teacher_id || "-"}
              </TableCell>

              <TableCell>
                {teacher.full_name || "-"}
              </TableCell>

              <TableCell>
                {teacher.department || "-"}
              </TableCell>

              <TableCell>
                {teacher.designation || "-"}
              </TableCell>

              <TableCell>
                {teacher.experience
                  ? `${teacher.experience} Years`
                  : "-"}
              </TableCell>

              <TableCell>
                {teacher.subject_name || "-"}
              </TableCell>

              <TableCell align="center">

                <IconButton
                  color="primary"
                  onClick={() => onEdit(teacher)}
                >
                  <EditIcon />
                </IconButton>

                <IconButton
                  color="error"
                  onClick={() => onDelete(teacher)}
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

export default TeacherTable;