import { Card, CardContent, Typography } from "@mui/material";

function StatCard({ title, value, color }) {
  return (
    <Card
      sx={{
        borderRadius: 3,
        boxShadow: 3,
      }}
    >
      <CardContent>
        <Typography
          color="text.secondary"
          gutterBottom
        >
          {title}
        </Typography>

        <Typography
          variant="h4"
          fontWeight="bold"
          sx={{ color }}
        >
          {value}
        </Typography>
      </CardContent>
    </Card>
  );
}

export default StatCard;