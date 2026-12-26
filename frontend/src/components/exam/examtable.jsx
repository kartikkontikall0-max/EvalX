import {
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  Paper,
  Button,
  IconButton,
} from "@mui/material";

import OpenInNewIcon from "@mui/icons-material/OpenInNew";
import EditIcon from "@mui/icons-material/Edit";
import DeleteIcon from "@mui/icons-material/Delete";

function ExamTable({ exams, onOpen, onEdit, onDelete }) {
  return (
    <TableContainer component={Paper}>
      <Table>
        <TableHead>
          <TableRow>
            <TableCell>
              <b>Exam Code</b>
            </TableCell>

            <TableCell>
              <b>Exam Name</b>
            </TableCell>

            <TableCell>
              <b>Semester</b>
            </TableCell>

            <TableCell>
              <b>Department</b>
            </TableCell>

            <TableCell align="center">
              <b>Open</b>
            </TableCell>

            <TableCell align="center">
              <b>Actions</b>
            </TableCell>
          </TableRow>
        </TableHead>

        <TableBody>
          {exams.map((exam) => (
            <TableRow key={exam.id}>

              <TableCell>
                {exam.exam_code || "-"}
              </TableCell>

              <TableCell>
                {exam.exam_name || "-"}
              </TableCell>

              <TableCell>
                {exam.semester ?? "-"}
              </TableCell>

              <TableCell>
                {exam.department || "-"}
              </TableCell>

              <TableCell align="center">
                <Button
                  variant="contained"
                  size="small"
                  startIcon={<OpenInNewIcon />}
                  onClick={() => onOpen(exam)}
                >
                  Open
                </Button>
              </TableCell>

              <TableCell align="center">

                <IconButton
                  color="primary"
                  onClick={() => onEdit(exam)}
                >
                  <EditIcon />
                </IconButton>

                <IconButton
                  color="error"
                  onClick={() => onDelete(exam)}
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

export default ExamTable;