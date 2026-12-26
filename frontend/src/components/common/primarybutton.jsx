import { Button } from "@mui/material";

function PrimaryButton({
  children,
  loading = false,
  ...props
}) {
  return (
    <Button
      fullWidth
      variant="contained"
      size="large"
      disabled={loading}
      sx={{
        mt: 2,
        py: 1.5,
        borderRadius: 3,
        textTransform: "none",
        fontWeight: 600,
      }}
      {...props}
    >
      {loading ? "Please wait..." : children}
    </Button>
  );
}

export default PrimaryButton;