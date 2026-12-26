import {
  Alert,
  Box,
  Button,
  Card,
  CardContent,
  CircularProgress,
  Divider,
  List,
  ListItem,
  Typography,
} from "@mui/material";
import { useCallback, useEffect, useState } from "react";

import adminService from "../../services/adminservice";

function RecentActivity() {
  const [activities, setActivities] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const loadActivity = useCallback(async () => {
    try {
      setLoading(true);
      setError("");
      const data = await adminService.getRecentActivity();
      setActivities(Array.isArray(data) ? data : []);
    } catch (err) {
      const msg =
        err?.response?.data?.message ||
        err?.response?.data?.error ||
        err?.message ||
        "Failed to load recent activities.";
      setError(msg);
      setActivities([]);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadActivity();
  }, [loadActivity]);

  return (
    <Card sx={{ mt: 2, borderRadius: 3 }}>
      <CardContent>
        <Typography variant="h6" fontWeight={700} gutterBottom>
          Recent Activities
        </Typography>

        {loading && (
          <Box sx={{ display: "flex", justifyContent: "center", py: 3 }}>
            <CircularProgress size={26} />
          </Box>
        )}

        {!loading && error && (
          <Alert
            severity="warning"
            action={
              <Button color="inherit" size="small" onClick={loadActivity}>
                Retry
              </Button>
            }
          >
            {error}
          </Alert>
        )}

        {!loading && !error && activities.length === 0 && (
          <Typography variant="body2" color="text.secondary" sx={{ py: 2 }}>
            No recent student answer evaluations recorded yet.
          </Typography>
        )}

        {!loading && !error && activities.length > 0 && (
          <List disablePadding>
            {activities.map((item, idx) => (
              <Box key={`${item.submitted_at || "ts"}-${item.full_name || "user"}-${idx}`}>
                <ListItem sx={{ px: 0 }}>
                  <Typography variant="body2">
                    <b>{item.full_name || "Student"}</b>
                    {" • "}
                    {item.status || "Pending"}
                    {" • "}
                    Final Marks: {item.final_marks ?? "-"}
                  </Typography>
                </ListItem>
                {idx < activities.length - 1 && <Divider />}
              </Box>
            ))}
          </List>
        )}
      </CardContent>
    </Card>
  );
}

export default RecentActivity;
