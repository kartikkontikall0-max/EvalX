import { createTheme } from "@mui/material/styles";
import colors from "./colors";
import typography from "./typography";

const theme = createTheme({
  palette: {
    mode: "light",
    primary: { main: colors.primary, dark: colors.primaryDark, contrastText: "#fff" },
    secondary: { main: colors.secondary, contrastText: "#fff" },
    success: { main: colors.success },
    warning: { main: colors.warning },
    error: { main: colors.error },
    info: { main: colors.info },
    background: { default: colors.background, paper: colors.paper },
    text: { primary: colors.textPrimary, secondary: colors.textSecondary },
    divider: colors.border,
  },
  typography,
  shape: { borderRadius: 14 },
  components: {
    MuiCssBaseline: { styleOverrides: {
      "*": { boxSizing: "border-box" },
      body: { margin: 0, background: colors.background, color: colors.textPrimary, WebkitFontSmoothing: "antialiased" },
      "::selection": { background: "#C7D2FE", color: colors.primaryDark },
      "::-webkit-scrollbar": { width: 8, height: 8 },
      "::-webkit-scrollbar-thumb": { background: "#CBD5E1", borderRadius: 10 },
    } },
    MuiButton: { defaultProps: { disableElevation: true }, styleOverrides: { root: { borderRadius: 10, minHeight: 42, paddingInline: 16 }, containedPrimary: { boxShadow: "0 8px 20px rgba(79,70,229,.18)" } } },
    MuiCard: { styleOverrides: { root: { border: `1px solid ${colors.border}`, boxShadow: "0 8px 28px rgba(16,24,40,.06)", backgroundImage: "none" } } },
    MuiPaper: { styleOverrides: { root: { backgroundImage: "none" } } },
    MuiTextField: { defaultProps: { variant: "outlined", size: "small" } },
    MuiOutlinedInput: { styleOverrides: { root: { borderRadius: 10, backgroundColor: "#fff", "&:hover .MuiOutlinedInput-notchedOutline": { borderColor: "#A5B4FC" }, "&.Mui-focused .MuiOutlinedInput-notchedOutline": { borderWidth: 2 } } } },
    MuiTableHead: { styleOverrides: { root: { backgroundColor: "#F8FAFC" } } },
    MuiTableCell: { styleOverrides: { head: { fontWeight: 750, color: colors.textSecondary }, root: { borderColor: colors.border } } },
    MuiChip: { styleOverrides: { root: { fontWeight: 700, borderRadius: 8 } } },
    MuiDialog: { styleOverrides: { paper: { borderRadius: 18, boxShadow: "0 24px 70px rgba(16,24,40,.18)" } } },
  },
});

export default theme;
