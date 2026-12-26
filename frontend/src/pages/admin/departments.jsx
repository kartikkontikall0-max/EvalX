import { useState, useEffect } from "react";
import { Typography, Button, Box } from "@mui/material";

import DepartmentTable from "../../components/department/DepartmentTable";
import SearchBar from "../../components/department/searchbar";
import DepartmentDialog from "../../components/department/departmentdialog";
import DeleteDialog from "../../components/department/deletedialog";
import departmentService from "../../services/departmentservice";
import { toast } from "react-toastify";

function Departments() {
  const [search, setSearch] = useState("");

  const [open, setOpen] = useState(false);
  const [editingId, setEditingId] = useState(null);

  const [deleteOpen, setDeleteOpen] = useState(false);
const [selectedDepartment, setSelectedDepartment] = useState(null);

  const [formData, setFormData] = useState({
    code: "",
    name: "",
    hod: "",
    description: "",
  });

 const [departments, setDepartments] = useState([]);

 useEffect(() => {
  loadDepartments();
}, []);

const loadDepartments = async () => {
  try {
    const data = await departmentService.getDepartments();
    setDepartments(data);
  } catch (error) {
    toast.error("Unable to load departments");
  }
};

const filteredDepartments = departments.filter((dept) =>
  dept.name.toLowerCase().includes(search.toLowerCase())
);

  const handleChange = (e) => {
    setFormData({
      ...formData,
      [e.target.name]: e.target.value,
    });
  };

  const handleEdit = (department) => {
  setEditingId(department.id);

  setFormData({
    code: department.code,
    name: department.name,
    hod: department.hod,
    description: department.description || "",
  });

  setOpen(true);
};

const handleDeleteClick = (department) => {
  setSelectedDepartment(department);
  setDeleteOpen(true);
};

  const handleSave = async () => {
  if (!formData.code || !formData.name || !formData.hod) {
    toast.error("Please fill all required fields.");
    return;
  }

  if (editingId) {

    try {

        const response = await departmentService.updateDepartment(
            editingId,
            formData
        );

        if (response.success) {

            toast.success(response.message);

            await loadDepartments();

        }

    } catch (error) {

        toast.error(
            error.response?.data?.message ||
            "Unable to update department"
        );

        return;

    }

} else {

    try {

        const response = await departmentService.addDepartment(formData);

        if (response.success) {

            toast.success(response.message);

            await loadDepartments();

        }

    } catch (error) {

        toast.error(error.response?.data?.message ||
            "Unable to add department"
        );

        return;

    }

}
if (editingId) {
  toast.success("Department updated successfully!");
} else {
  toast.success("Department added successfully!");
}
  setEditingId(null);

  setOpen(false);

  setFormData({
    code: "",
    name: "",
    hod: "",
    description: "",
  });
};

const handleDelete = async () => {

    try {

        const response =
            await departmentService.deleteDepartment(
                selectedDepartment.id
            );

        if (response.success) {

            toast.success(response.message);

            await loadDepartments();

        }

        setDeleteOpen(false);

        setSelectedDepartment(null);

    } catch (error) {

        toast.error(
            error.response?.data?.message ||
            "Unable to delete department"
        );

    }

};
  return (
    <>
      <Box
  sx={{
    display: "flex",
    justifyContent: "space-between",
    alignItems: "center",
    mb: 2,
  }}
>
        <Typography variant="h4" fontWeight="bold">
          Departments
        </Typography>

        <Button
  variant="contained"
  onClick={() => {
    setEditingId(null);

    setFormData({
      code: "",
      name: "",
      hod: "",
      description: "",
    });

    setOpen(true);
  }}
>
  Add Department
</Button>
      </Box>

      <SearchBar
        value={search}
        onChange={(e) => setSearch(e.target.value)}
      />

      <DepartmentTable
  departments={filteredDepartments}
  onEdit={handleEdit}
    onDelete={handleDeleteClick}
/>

      <DepartmentDialog
        open={open}
        onClose={() => setOpen(false)}
        formData={formData}
        onChange={handleChange}
        onSave={handleSave}
      />
      <DeleteDialog
       open={deleteOpen}
       onClose={() => setDeleteOpen(false)}
       onDelete={handleDelete}
       />
    </>
  );
}

export default Departments;