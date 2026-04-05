/**
 * Settings Page
 * User settings and preferences
 */
import { useState } from 'react'
import { motion } from 'framer-motion'
import { User, Target, Lock, Bell } from 'lucide-react'

import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { Slider } from '@/components/ui/slider'
import { useAuthStore } from '@/stores/authStore'
import { useUpdateGoals, useChangePassword } from '@/hooks/useAuth'
import { toast } from 'sonner'

export function Settings() {
  const { user } = useAuthStore()
  const updateGoals = useUpdateGoals()
  const changePassword = useChangePassword()
  
  const [goals, setGoals] = useState({
    calories: user?.goals.calories || 2000,
    protein: user?.goals.protein || 150,
    carbs: user?.goals.carbs || 250,
    fat: user?.goals.fat || 65,
    water_ml: user?.goals.water_ml || 2500,
  })
  
  const [passwordData, setPasswordData] = useState({
    currentPassword: '',
    newPassword: '',
    confirmPassword: '',
  })

  const handleSaveGoals = async () => {
    await updateGoals.mutateAsync(goals)
  }

  const handleChangePassword = async () => {
    if (passwordData.newPassword !== passwordData.confirmPassword) {
      toast.error('Passwords do not match')
      return
    }
    
    await changePassword.mutateAsync({
      current_password: passwordData.currentPassword,
      new_password: passwordData.newPassword,
    })
    
    setPasswordData({
      currentPassword: '',
      newPassword: '',
      confirmPassword: '',
    })
  }

  return (
    <motion.div
      initial={{ opacity: 0, y: 20 }}
      animate={{ opacity: 1, y: 0 }}
      className="space-y-6 p-6"
    >
      <div>
        <h1 className="text-2xl font-bold text-slate-100">Settings</h1>
        <p className="text-slate-500">Manage your account and preferences</p>
      </div>

      <Tabs defaultValue="profile" className="space-y-6">
        <TabsList className="bg-slate-800">
          <TabsTrigger value="profile" className="data-[state=active]:bg-slate-700">
            <User className="mr-2 h-4 w-4" />
            Profile
          </TabsTrigger>
          <TabsTrigger value="goals" className="data-[state=active]:bg-slate-700">
            <Target className="mr-2 h-4 w-4" />
            Goals
          </TabsTrigger>
          <TabsTrigger value="security" className="data-[state=active]:bg-slate-700">
            <Lock className="mr-2 h-4 w-4" />
            Security
          </TabsTrigger>
        </TabsList>

        {/* Profile Tab */}
        <TabsContent value="profile">
          <Card className="border-slate-800 bg-slate-900/50">
            <CardHeader>
              <CardTitle className="text-lg text-slate-200">Profile Information</CardTitle>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="grid gap-4 sm:grid-cols-2">
                <div className="space-y-2">
                  <Label className="text-slate-300">First Name</Label>
                  <Input
                    value={user?.first_name || ''}
                    readOnly
                    className="border-slate-700 bg-slate-800 text-slate-400"
                  />
                </div>
                <div className="space-y-2">
                  <Label className="text-slate-300">Last Name</Label>
                  <Input
                    value={user?.last_name || ''}
                    readOnly
                    className="border-slate-700 bg-slate-800 text-slate-400"
                  />
                </div>
              </div>
              <div className="space-y-2">
                <Label className="text-slate-300">Email</Label>
                <Input
                  value={user?.email || ''}
                  readOnly
                  className="border-slate-700 bg-slate-800 text-slate-400"
                />
              </div>
            </CardContent>
          </Card>
        </TabsContent>

        {/* Goals Tab */}
        <TabsContent value="goals">
          <Card className="border-slate-800 bg-slate-900/50">
            <CardHeader>
              <CardTitle className="text-lg text-slate-200">Nutrition Goals</CardTitle>
            </CardHeader>
            <CardContent className="space-y-6">
              {/* Calories */}
              <div className="space-y-2">
                <div className="flex justify-between">
                  <Label className="text-slate-300">Daily Calories</Label>
                  <span className="text-emerald-400">{goals.calories} cal</span>
                </div>
                <Slider
                  value={[goals.calories]}
                  onValueChange={([value]) => setGoals({ ...goals, calories: value })}
                  min={1000}
                  max={5000}
                  step={50}
                />
              </div>

              {/* Protein */}
              <div className="space-y-2">
                <div className="flex justify-between">
                  <Label className="text-slate-300">Protein</Label>
                  <span className="text-rose-400">{goals.protein}g</span>
                </div>
                <Slider
                  value={[goals.protein]}
                  onValueChange={([value]) => setGoals({ ...goals, protein: value })}
                  min={50}
                  max={300}
                  step={5}
                />
              </div>

              {/* Carbs */}
              <div className="space-y-2">
                <div className="flex justify-between">
                  <Label className="text-slate-300">Carbohydrates</Label>
                  <span className="text-amber-400">{goals.carbs}g</span>
                </div>
                <Slider
                  value={[goals.carbs]}
                  onValueChange={([value]) => setGoals({ ...goals, carbs: value })}
                  min={50}
                  max={500}
                  step={5}
                />
              </div>

              {/* Fat */}
              <div className="space-y-2">
                <div className="flex justify-between">
                  <Label className="text-slate-300">Fat</Label>
                  <span className="text-blue-400">{goals.fat}g</span>
                </div>
                <Slider
                  value={[goals.fat]}
                  onValueChange={([value]) => setGoals({ ...goals, fat: value })}
                  min={20}
                  max={150}
                  step={5}
                />
              </div>

              {/* Water */}
              <div className="space-y-2">
                <div className="flex justify-between">
                  <Label className="text-slate-300">Daily Water Goal</Label>
                  <span className="text-cyan-400">{goals.water_ml}ml</span>
                </div>
                <Slider
                  value={[goals.water_ml]}
                  onValueChange={([value]) => setGoals({ ...goals, water_ml: value })}
                  min={1000}
                  max={5000}
                  step={100}
                />
              </div>

              <Button
                onClick={handleSaveGoals}
                disabled={updateGoals.isPending}
                className="bg-emerald-500 hover:bg-emerald-600"
              >
                {updateGoals.isPending ? 'Saving...' : 'Save Goals'}
              </Button>
            </CardContent>
          </Card>
        </TabsContent>

        {/* Security Tab */}
        <TabsContent value="security">
          <Card className="border-slate-800 bg-slate-900/50">
            <CardHeader>
              <CardTitle className="text-lg text-slate-200">Change Password</CardTitle>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="space-y-2">
                <Label className="text-slate-300">Current Password</Label>
                <Input
                  type="password"
                  value={passwordData.currentPassword}
                  onChange={(e) => setPasswordData({ ...passwordData, currentPassword: e.target.value })}
                  className="border-slate-700 bg-slate-800 text-slate-200"
                />
              </div>
              <div className="space-y-2">
                <Label className="text-slate-300">New Password</Label>
                <Input
                  type="password"
                  value={passwordData.newPassword}
                  onChange={(e) => setPasswordData({ ...passwordData, newPassword: e.target.value })}
                  className="border-slate-700 bg-slate-800 text-slate-200"
                />
              </div>
              <div className="space-y-2">
                <Label className="text-slate-300">Confirm New Password</Label>
                <Input
                  type="password"
                  value={passwordData.confirmPassword}
                  onChange={(e) => setPasswordData({ ...passwordData, confirmPassword: e.target.value })}
                  className="border-slate-700 bg-slate-800 text-slate-200"
                />
              </div>
              <Button
                onClick={handleChangePassword}
                disabled={changePassword.isPending}
                className="bg-emerald-500 hover:bg-emerald-600"
              >
                {changePassword.isPending ? 'Changing...' : 'Change Password'}
              </Button>
            </CardContent>
          </Card>
        </TabsContent>
      </Tabs>
    </motion.div>
  )
}
