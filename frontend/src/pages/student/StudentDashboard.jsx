import React from "react";
import {Box,Grid,Card,CardContent,Typography,Button,Avatar,Stack,Chip} from "@mui/material";
import {AutoGraph,MenuBook,Assessment,RateReview,ArrowForward,School,EmojiEvents} from "@mui/icons-material";
import {useNavigate} from "react-router-dom";

export default function StudentDashboard(){
 const navigate=useNavigate();
 const cards=[
  {icon:<MenuBook/>,title:"My Exams",text:"View your examinations and assigned subjects.",button:"View Exams",path:"/student/exams",bg:"#eaf4ff",color:"#1565c0"},
  {icon:<Assessment/>,title:"My Results",text:"View marks, subject performance and result status.",button:"View Results",path:"/student/results",bg:"#eaf9f0",color:"#16804a"},
  {icon:<RateReview/>,title:"Revaluation",text:"Track revaluation applications and revised marks.",button:"View Revaluation",path:"/student/revaluation",bg:"#fff5e8",color:"#d97706"}
 ];
 return <Box sx={{p:{xs:2,md:4},background:"#f7f9fc",minHeight:"100vh"}}>
  <Card sx={{mb:4,borderRadius:5,overflow:"hidden",background:"linear-gradient(135deg,#0d47a1,#1565c0 55%,#00acc1)",color:"white"}}>
   <CardContent sx={{p:{xs:3,md:5}}}><Stack direction={{xs:"column",sm:"row"}} spacing={3} alignItems="center">
    <Avatar sx={{width:78,height:78,bgcolor:"rgba(255,255,255,.16)"}}><School sx={{fontSize:42}}/></Avatar>
    <Box sx={{flex:1}}><Typography variant="overline" sx={{letterSpacing:2,opacity:.8}}>STUDENT PORTAL</Typography>
    <Typography variant="h3" fontWeight={800} sx={{fontSize:{xs:"2rem",md:"3rem"}}}>Welcome back!</Typography>
    <Typography sx={{mt:1,opacity:.86}}>Track examinations, evaluated answers and results in one place.</Typography></Box>
    <Chip icon={<AutoGraph/>} label="AI Evaluation" sx={{color:"white",bgcolor:"rgba(255,255,255,.14)"}}/>
   </Stack></CardContent>
  </Card>
  <Grid container spacing={3}>{cards.map(c=><Grid size={{xs:12,md:4}} key={c.title}>
   <Card sx={{height:"100%",borderRadius:4,border:"1px solid #e7ebf2",boxShadow:"0 8px 30px rgba(25,50,80,.06)",transition:".2s","&:hover":{transform:"translateY(-5px)",boxShadow:"0 16px 40px rgba(25,50,80,.12)"}}}>
    <CardContent sx={{p:3.5}}><Avatar sx={{bgcolor:c.bg,color:c.color,width:56,height:56,mb:2}}>{c.icon}</Avatar>
    <Typography variant="h6" fontWeight={800}>{c.title}</Typography><Typography color="text.secondary" sx={{mt:1,minHeight:48}}>{c.text}</Typography>
    <Button endIcon={<ArrowForward/>} onClick={()=>navigate(c.path)} sx={{mt:2,fontWeight:700,color:c.color}}>{c.button}</Button>
    </CardContent></Card>
  </Grid>)}</Grid>
  <Card sx={{mt:4,borderRadius:4,border:"1px solid #e7ebf2",boxShadow:"none"}}><CardContent sx={{p:3}}>
   <Stack direction="row" spacing={2} alignItems="center"><EmojiEvents sx={{color:"#f59e0b"}}/><Box><Typography fontWeight={700}>Your academic journey</Typography><Typography variant="body2" color="text.secondary">Results appear after answer-sheet evaluation is completed.</Typography></Box></Stack>
  </CardContent></Card>
 </Box>;
}
