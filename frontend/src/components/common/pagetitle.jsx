import { Typography } from "@mui/material";

function PageTitle({ title, subtitle }) {
  return (
    <>
      <Typography variant="h4" fontWeight={700} gutterBottom>
        {title}
      </Typography>

      <Typography color="text.secondary">
        {subtitle}
      </Typography>
    </>
  );
}

export default PageTitle;