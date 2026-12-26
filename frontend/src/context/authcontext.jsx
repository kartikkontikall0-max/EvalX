import {
  createContext,
  useContext,
  useState
} from "react";

const AuthContext = createContext({
  user: null,
  login: () => {},
  logout: () => {},
});

export function AuthProvider({ children }) {

  const [user, setUser] = useState(() => {
    try {
      const savedUser = localStorage.getItem("user");
      if (!savedUser || savedUser === "undefined") {
        return null;
      }
      return JSON.parse(savedUser);
    } catch {
      localStorage.removeItem("user");
      return null;
    }
  });


  // =========================================================
  // LOGIN
  // =========================================================

  const login = (userData) => {

    // Support both:
    //
    // login({
    //   id: 16,
    //   role: "teacher"
    // })
    //
    // and:
    //
    // login({
    //   success: true,
    //   token: "...",
    //   user: {
    //     id: 16,
    //     role: "teacher"
    //   }
    // })

    const actualUser =
      userData?.user || userData;


    console.log(
      "AUTH USER:",
      actualUser
    );


    setUser(actualUser);


    localStorage.setItem(
      "user",
      JSON.stringify(actualUser)
    );

  };


  // =========================================================
  // LOGOUT
  // =========================================================

  const logout = () => {

    setUser(null);

    localStorage.removeItem("user");

    localStorage.removeItem("token");

  };


  return (

    <AuthContext.Provider
      value={{
        user,
        login,
        logout,
      }}
    >

      {children}

    </AuthContext.Provider>

  );
}


export const useAuth = () =>
  useContext(AuthContext);