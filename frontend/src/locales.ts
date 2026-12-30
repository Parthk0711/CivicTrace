import { messages } from './messages'
export const translations: Record<string, Record<string, string>> = {
  hi: {
    'Overview': 'अवलोकन', 'Report an Issue': 'समस्या दर्ज करें', 'My Complaints': 'मेरी शिकायतें',
    'Track Complaint': 'शिकायत ट्रैक करें', 'Pending Verifications': 'लंबित सत्यापन', 'Notifications': 'सूचनाएँ',
    'Public Dashboard': 'सार्वजनिक डैशबोर्ड', 'Settings': 'सेटिंग्स', 'Sign out': 'साइन आउट',
    'Describe the issue': 'समस्या का वर्णन करें', 'Provide location': 'स्थान बताएं', 'Upload evidence': 'साक्ष्य अपलोड करें',
    'Review and submit': 'समीक्षा और सबमिट', 'Title': 'शीर्षक', 'Description': 'विवरण', 'Category': 'श्रेणी',
    'Priority': 'प्राथमिकता', 'Address': 'पता', 'Ward or locality': 'वार्ड या इलाका',
    'Photographs': 'तस्वीरें', 'Next': 'आगे', 'Back': 'पीछे', 'Submit complaint': 'शिकायत सबमिट करें',
    'Accept Resolution': 'समाधान स्वीकार करें', 'Reject Resolution': 'समाधान अस्वीकार करें',
    'Enter all required fields.': 'सभी आवश्यक फ़ील्ड भरें।', 'Submitted': 'सबमिट की गई', 'Assigned': 'आवंटित',
    'In Progress': 'कार्य जारी', 'Awaiting Citizen Verification': 'नागरिक सत्यापन लंबित', 'Citizen Verified': 'नागरिक द्वारा सत्यापित',
    'Disputed': 'विवादित', 'Reopened': 'फिर से खोली गई', 'Supervisor Closed': 'पर्यवेक्षक द्वारा बंद',
  },
  mr: {
    'Overview': 'आढावा', 'Report an Issue': 'समस्या नोंदवा', 'My Complaints': 'माझ्या तक्रारी',
    'Track Complaint': 'तक्रारीचा मागोवा घ्या', 'Pending Verifications': 'प्रलंबित पडताळणी', 'Notifications': 'सूचना',
    'Public Dashboard': 'सार्वजनिक डॅशबोर्ड', 'Settings': 'सेटिंग्ज', 'Sign out': 'साइन आउट',
    'Describe the issue': 'समस्येचे वर्णन करा', 'Provide location': 'ठिकाण सांगा', 'Upload evidence': 'पुरावा अपलोड करा',
    'Review and submit': 'पुनरावलोकन आणि सबमिट', 'Title': 'शीर्षक', 'Description': 'वर्णन', 'Category': 'श्रेणी',
    'Priority': 'प्राधान्य', 'Address': 'पत्ता', 'Ward or locality': 'प्रभाग किंवा परिसर',
    'Photographs': 'छायाचित्रे', 'Next': 'पुढे', 'Back': 'मागे', 'Submit complaint': 'तक्रार सबमिट करा',
    'Accept Resolution': 'निराकरण स्वीकारा', 'Reject Resolution': 'निराकरण नाकारा',
    'Enter all required fields.': 'सर्व आवश्यक माहिती भरा.', 'Submitted': 'सबमिट केली', 'Assigned': 'नेमून दिली',
    'In Progress': 'काम सुरू', 'Awaiting Citizen Verification': 'नागरिक पडताळणी प्रलंबित', 'Citizen Verified': 'नागरिकाने पडताळले',
    'Disputed': 'वादग्रस्त', 'Reopened': 'पुन्हा उघडली', 'Supervisor Closed': 'पर्यवेक्षकाने बंद केली',
  },
}

translations.en = {}
for (const [key,mr,hi,en] of messages) {
  translations.mr[key]=mr
  translations.hi[key]=hi
  if (en) translations.en[key]=en
}
