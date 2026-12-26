import { Box, Typography } from "@mui/material";
import SchoolIcon from "@mui/icons-material/School";

function Logo() {
  return (
    <Box display="flex" alignItems="center" gap={1}>
      <SchoolIcon color="primary" sx={{ fontSize: 42 }} />

      <Box>
        <Typography variant="h6" fontWeight={700}>
          AI Evaluator
        </Typography>

        <Typography variant="body2" color="text.secondary">
          Automated Answer Sheet Evaluation
        </Typography>
      </Box>
    </Box>
  );
}

export default Logo;